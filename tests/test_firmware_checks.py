"""Rules our compiled firmware must keep, whatever happens while it runs."""
from pathlib import Path
import re
import shutil
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "openfw"))
import build  # noqa: E402
import check  # noqa: E402


def altered(tmp_path, monkeypatch, file, old, new, target="main"):
    """Build a copy of the firmware with one change."""
    if not build.find_tool("arm-none-eabi-gcc"):
        pytest.skip("arm-none-eabi-gcc not installed")
    source = tmp_path / "openfw"
    shutil.copytree(build.HERE, source)
    text = (source / file).read_text(encoding="utf-8")
    assert text.count(old) == 1, (file, old)
    (source / file).write_text(text.replace(old, new), encoding="utf-8")
    monkeypatch.setattr(build, "HERE", source)
    return build.build(target, tmp_path / "out")


@pytest.mark.parametrize("target", ["main", "panel", "pedals", "motor"])
def test_built_programs_do_only_what_they_may(tmp_path, target):
    if not build.find_tool("arm-none-eabi-gcc"):
        pytest.skip("arm-none-eabi-gcc not installed")
    found = check.check(build.build(target, tmp_path).with_suffix(".elf"), target)
    assert found.problems == [] and found.known > 40
    assert found.stack < 1024  # far below what is free, and tests/monkey.py compares it with real use


LOOP = "        own_buttons_poll();\n"


@pytest.mark.parametrize("line,problem", [
    ("REG32(0x40022008u) = 0x45670123u;", "can lock the chip"),
    ("FLASH_CR = 0x10u;", "must not touch the flash controller"),
    ("REG32(0x08004000u) = 0;", "into the loader"),
    ("GPIO_ODR(0x40011400u) = 1u;", "isn't on the list"),
    ("((void (*)(void))(u32)REG32(0x20000100u))();", "through a pointer"),
    ("{ volatile u8 big[60000]; big[now_ms] = 1; big[0] = big[now_ms]; }", "bytes of stack"),
], ids=["option bytes", "flash", "loader", "register", "pointer", "stack"])
def test_the_check_notices(tmp_path, monkeypatch, line, problem):
    image = altered(tmp_path, monkeypatch, "main/main.c", LOOP, f"        {line}\n{LOOP}")
    assert any(problem in p for p in check.check(image.with_suffix(".elf"), "main").problems)


def test_the_check_notices_an_erase_of_another_page(tmp_path, monkeypatch):
    image = altered(tmp_path, monkeypatch, "main/recovery.c", "FLASH_AR = SAVED_PAGE;", "FLASH_AR = 0x0803A000u;")
    assert any("isn't ours" in p for p in check.check(image.with_suffix(".elf"), "main").problems)


@pytest.mark.parametrize("old,new,problem", [
    ("FLASH_AR = SAVED;", "FLASH_AR = 0x08000000u;", "isn't ours"),
    ("    settings_load();", "    *(volatile u16 *)0x08002000u = 0;\n    settings_load();", "into the loader"),
], ids=["erase", "write"])
def test_the_pedals_loader_is_watched(tmp_path, monkeypatch, old, new, problem):
    """Stock's pedals program rewrites its own loader. Ours never may."""
    image = altered(tmp_path, monkeypatch, "pedals/main.c", old, new, "pedals")
    assert any(problem in p for p in check.check(image.with_suffix(".elf"), "pedals").problems)


def test_only_named_functions_may_touch_the_power_stage(tmp_path, monkeypatch):
    image = altered(tmp_path, monkeypatch, "motor/main.c", "static float speed(void)\n{\n", "__attribute__((noinline)) static void sneak(void) { TIM_CCR1(TIM1) = 0; }\n\nstatic float speed(void)\n{\n    sneak();\n", "motor")
    assert any("power stage" in p for p in check.check(image.with_suffix(".elf"), "motor").problems)


def test_the_check_notices_a_circle_of_calls(tmp_path, monkeypatch):
    circle = ("static void again(u32 n);\n__attribute__((noinline)) static void once(u32 n) { if (n) again(n - 1u); now_ms++; }\n"
              "__attribute__((noinline)) static void again(u32 n) { if (n) once(n - 1u); now_ms++; }\n\nint main(void)\n{")
    source = (ROOT / "openfw/main/main.c").read_text(encoding="utf-8").replace("\r\n", "\n")
    before, body = source.split("int main(void)\n{")
    image = altered(tmp_path, monkeypatch, "main/main.c", "int main(void)\n{" + body,
                    circle + body.replace(LOOP, f"        once(now_ms);\n{LOOP}"))
    assert any("calls itself" in p for p in check.check(image.with_suffix(".elf"), "main").problems)


def test_a_check_that_sees_nothing_fails(tmp_path):
    if not build.find_tool("arm-none-eabi-gcc"):
        pytest.skip("arm-none-eabi-gcc not installed")
    elf = build.build("panel", tmp_path).with_suffix(".elf")
    assert any("proves nothing" in p for p in check.check(elf, "main").problems)


def test_every_rule_is_held_by_something():
    tests = set()
    for path in Path(__file__).parent.glob("test_*.py"):
        tests |= set(re.findall(r"^def (test_\w+)", path.read_text(encoding="utf-8"), re.M))
    rows = re.findall(r"^\| ([A-Z]+-\d+) \| (.+?) \| (.+?) \|$", (ROOT / "openfw/RULES.md").read_text(encoding="utf-8"), re.M)
    numbers = [number for number, _, _ in rows]
    assert len(rows) >= 20 and len(set(numbers)) == len(numbers)
    for number, _, held in rows:
        named = set(re.findall(r"`(test_\w+)`", held))
        assert named or "**Wheel**" in held, f"{number} has no test and no check on the wheel"
        assert named <= tests, f"{number} names tests that don't exist: {named - tests}"
