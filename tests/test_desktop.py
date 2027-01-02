"""The Windows program, without Windows: what its pages may ask for, and its helper that changes firmware."""
import json
from pathlib import Path
import re
import time

import pytest

from openvelocity import companion, desktop, desktop_page, installer, real_link
from openvelocity.updates import UpdateProblem


def bridge(updates=None):
    return desktop.Bridge(companion.Companion(companion.Latest(), info_fn=dict, health_fn=lambda _a: {}, updates=updates))


def public(thing):
    return {name for name in dir(thing) if not name.startswith("_")}


def test_the_pages_can_ask_only_this():
    """pywebview hands every public name to the page."""
    assert public(bridge()) == {"call", "unsaved", "save_file", "choose_stock"}


def test_questions_get_the_same_answers_as_in_the_browser():
    made = bridge()
    assert made.call("/api/state") == {"status": 200, "body": made._app.latest.snapshot()}
    assert made.call("/api/settings/check", json.dumps({"settings": 3}))["status"] == 400
    assert made.call("/api/firmware", '{"goal": "ours"}')["status"] == 503
    for path in ("/", "/settings", "file:///x", "http://example.com/api/", None):
        assert made.call(path)["status"] == 404


def test_closing_with_unsaved_settings_asks(monkeypatch):
    made, asked = bridge(), []
    monkeypatch.setattr(desktop, "message", lambda text, ask=False: asked.append(text) or False)
    assert made._may_close() and not asked
    made.unsaved(True)
    assert not made._may_close() and len(asked) == 1


def test_the_pages_are_whole_and_load_nothing_from_outside():
    html = desktop_page.app_html()
    assert html.count("</script>") == 1, "a page inside would end the frame's own script"
    assert "http:" not in html.replace("http://www.w3.org", "") and "https:" not in html


def test_the_window_stays_open_while_an_update_runs(monkeypatch):
    class Updates:
        busy = True
    made, told = bridge(Updates), []
    monkeypatch.setattr(desktop, "message", lambda text, ask=False: told.append(text) or True)
    assert not made._may_close() and len(told) == 1
    Updates.busy = False
    assert made._may_close()


def change(folder, *more):
    return desktop.change(["ours", str(folder / "x.ovfw"), "--stock", str(folder / "none"), "--write", "--notes", str(folder), *more])


def far(folder):
    return json.loads((folder / installer.HOW_FAR).read_text())


def test_the_helper_stops_without_the_stock_file_and_says_so_in_the_notes(tmp_path):
    (tmp_path / "x.ovfw").write_bytes(b"none")
    assert change(tmp_path) == 1
    assert (tmp_path / installer.PROGRESS).read_text().startswith("STOPPED: No usable copy")
    assert far(tmp_path) == {"part": 0.0, "code": 1}


def test_the_helper_tells_how_far_it_is_and_gives_the_tool_its_yes(tmp_path, monkeypatch):
    seen = []

    def main(argv, person):
        class Link:
            gate = type("Gate", (), {"next": 3, "plan": range(12)})
        person._watch(Link)
        end = time.monotonic() + 10
        while time.monotonic() < end:   # the helper writes it from another thread
            try:
                if (now := far(tmp_path))["part"]:
                    seen.append(now)
                    break
            except (OSError, ValueError):   # not there yet, or half written
                pass
            time.sleep(0.01)
        seen.append(person._ask('Type "write ours to my wheel" to go on: '))
        return 0
    monkeypatch.setattr(real_link, "main", main)
    assert change(tmp_path) == 0
    assert seen == [{"part": 0.25, "code": None}, "write ours to my wheel"] and far(tmp_path)["code"] == 0


@pytest.mark.parametrize("bad", [ValueError("x"), SystemExit(2)])
def test_a_broken_helper_never_looks_like_success(tmp_path, monkeypatch, bad):
    def main(argv, person):
        raise bad
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(real_link, "main", main)
    assert change(tmp_path) == 1 and far(tmp_path)["code"] == 1


def test_no_program_it_starts_can_show_a_black_window():
    """The app has no command window of its own, so Windows would open one for each."""
    found = 0
    for path in Path(desktop.__file__).parent.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        for call in re.finditer(r"subprocess\.(?:run|Popen|call|check_output)\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)", text):
            found += 1
            assert "creationflags" in call[0], f"{path.name}: {call[0][:60]}"
    assert found == 4


@pytest.mark.parametrize("name", ["base", "pedals", "other"])
def test_choosing_a_stock_file_keeps_only_the_exact_one(tmp_path, monkeypatch, name):
    from openvelocity import updates
    monkeypatch.setitem(installer.APPROVED, "stock", installer.fingerprint(b"base"))
    monkeypatch.setitem(installer.PEDALS_APPROVED, "stock", installer.fingerprint(b"pedals"))
    monkeypatch.setattr(installer, "StockPackage", lambda data: data)
    made = updates.Updates(None, tmp_path, lambda: None, [tmp_path / "app" / "stock" / installer.STOCK_FILE])
    (tmp_path / "mine.bin").write_bytes(name.encode())
    wanted = {"base": installer.STOCK_FILE, "pedals": installer.PEDALS_FILE}.get(name)
    if wanted is None:
        with pytest.raises(UpdateProblem):
            made.add_stock(tmp_path / "mine.bin")
        assert not (tmp_path / "app").exists()
    else:
        made.add_stock(tmp_path / "mine.bin")
        assert (tmp_path / "app" / "stock" / wanted).read_bytes() == name.encode()
