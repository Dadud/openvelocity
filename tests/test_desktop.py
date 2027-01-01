"""The Windows program, without Windows: what its pages may ask for, and the person at the update window."""
import json
import threading
import time

import pytest

from openvelocity import companion, desktop, desktop_page, real_link
from openvelocity.updates import UpdateProblem


def bridge(updates=None):
    return desktop.Bridge(companion.Companion(companion.Latest(), info_fn=dict, health_fn=lambda _a: {}, updates=updates))


def public(thing):
    return {name for name in dir(thing) if not name.startswith("_")}


def test_the_pages_can_ask_only_this():
    """pywebview hands every public name to the page."""
    assert public(bridge()) == {"call", "unsaved", "save_file", "choose_stock"}
    assert public(desktop.Person()) == {"state", "type"}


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
    for text in (html, desktop_page.CHANGE_HTML):
        assert "http:" not in text.replace("http://www.w3.org", "") and "https:" not in text


def asking(person, question='Type "write stock to my wheel" to go on: '):
    got = []
    thread = threading.Thread(target=lambda: got.append(person._ask(question)), daemon=True)
    thread.start()
    while not person.state()["question"]:
        time.sleep(0.001)
    return thread, got


def test_the_update_window_hands_over_what_was_typed_once():
    person = desktop.Person()
    person.type("too early")
    thread, got = asking(person)
    person.type("write stock to my wheel")
    person.type("something else")
    thread.join(5)
    assert got == ["write stock to my wheel"]


def test_the_window_closes_before_the_sentence_and_never_during_a_write():
    person = desktop.Person()
    thread, got = asking(person)
    assert person._may_close()
    thread.join(5)
    assert got == [""], "closing it means no"
    person = desktop.Person()
    thread, _ = asking(person)
    person.type("write stock to my wheel")
    thread.join(5)
    assert not person._may_close() and person.state()["stay"]
    person._end(0)
    assert person._may_close()


def test_how_far_it_is():
    class Link:
        gate = None
    person = desktop.Person()
    person._watch(Link)
    assert person.state()["part"] == 0
    Link.gate = type("Gate", (), {"next": 3, "plan": range(12)})
    assert person.state()["part"] == 0.25


def test_the_tool_talks_to_the_window_and_stops_without_the_stock_file(tmp_path):
    person = desktop.Person()
    (tmp_path / "x.ovfw").write_bytes(b"none")
    code = real_link.main(["ours", str(tmp_path / "x.ovfw"), "--stock", str(tmp_path / "none"), "--write", "--notes", str(tmp_path)], person)
    assert code == 1 and person.state()["lines"][0].startswith("STOPPED: No usable copy")


@pytest.mark.parametrize("name", ["base", "pedals", "other"])
def test_choosing_a_stock_file_keeps_only_the_exact_one(tmp_path, monkeypatch, name):
    from openvelocity import installer, updates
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
