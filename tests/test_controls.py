"""Binds, screen mode and media keys of our own main-chip firmware, on the simulated wheel."""
from dataclasses import replace

import pytest

from openvelocity import race_reports
from openvelocity.settings import CONTROLS, Bind, ScreenJobs, Settings, Way, Ways
from test_main_firmware import image, motor_status, ready  # noqa: F401
from test_main_menu import A, B, DASH, DOWN, FORCE, NONE, RIGHT, SELECT, SPRING, wheel  # noqa: F401

X, Y, LSB = b"\4\0\0", b"\10\0\0", b"\0\x40\0"
SPARE_1, SPARE_2 = 45 * 8, 45 * 8 + 1  # buttons 101 and 102 in the report
VOLUME_UP, VOLUME_DOWN, MUTE, PLAY = 1, 2, 4, 8


def bind(wheel, *binds, **more):
    wheel.write(replace(Settings(), binds=binds, **more)) or pytest.fail("refused")
    return wheel.run(5)


def names(wheel):
    return set(race_reports.decode_controls(wheel.b.report()).button_names)


def media(wheel):
    answer = wheel.b.request(0xA1, 1, 0x014E, 0, 2)
    assert len(answer) == 2 and answer[0] == 0x4E
    return answer[1]


def packets(wheel, ms, buttons=NONE, others=None, dials=(0, 0)):
    """Collect what the wheel sends by itself while its position keeps changing: (ms, media keys)."""
    came = []

    def each(i):
        wheel.position += 100
        wheel.b.serial(5, motor_status(wheel.position))  # something new to report every millisecond
        packet = wheel.b.packet(1)
        if packet and packet[0] == 0x4E:
            assert len(packet) == 2
            came.append((i, packet[1]))
        elif packet and others is not None:
            others.append(packet)

    wheel.run(ms, buttons, dials, each)
    return came


def long_press(wheel, buttons, slot):
    """Hold until just before a long press counts."""
    wheel.run(20, buttons)
    at = wheel.b.symbols["binds"] + 8 * slot
    now = wheel.b.word(at)
    assert now >> 16 & 255 == 1 and 5 <= now & 0xFFFF <= 25
    wheel.b.poke(at, now & ~0xFFFF | 490)
    return wheel


def test_push_to_talk_acts_at_once_and_until_release(wheel):  # noqa: F811
    bind(wheel, Bind("lsb", "button_101"))
    wheel.run(8, LSB)
    assert wheel.game() == {SPARE_1} and names(wheel) == {f"#{SPARE_1}"}  # and the button's own job is gone
    wheel.run(700, LSB)
    assert wheel.game() == {SPARE_1}
    wheel.run(8)
    assert wheel.game() == set()


def test_short_and_long_press(wheel):  # noqa: F811
    bind(wheel, Bind("lsb", "button_101", "mute"))
    wheel.run(100, LSB)
    assert wheel.game() == set() and media(wheel) == 0  # not decided yet
    wheel.run(15)
    assert wheel.game() == {SPARE_1}
    wheel.run(60)
    assert wheel.game() == set()
    long_press(wheel, LSB, 0).run(5, LSB)
    assert media(wheel) == 0
    wheel.run(20, LSB)
    assert media(wheel) == MUTE and wheel.game() == set()
    wheel.run(100, LSB)
    assert media(wheel) == MUTE
    wheel.run(10)
    assert media(wheel) == 0
    wheel.run(60)
    assert wheel.game() == set()  # letting go of a long press isn't a short one


def test_a_long_press_can_be_added_to_the_usual_job(wheel):  # noqa: F811
    bind(wheel, Bind("y", "usual", "button_102"))
    wheel.run(50, Y)
    assert not names(wheel)
    wheel.run(15)
    assert names(wheel) == {"Y"}
    long_press(wheel, Y, 0).run(25, Y)
    assert names(wheel) == {f"#{SPARE_2}"}


def test_a_bind_can_be_nothing(wheel):  # noqa: F811
    bind(wheel, Bind("y"))
    wheel.run(20, Y)
    assert wheel.game() == set()


@pytest.mark.parametrize("part", range(4))
def test_every_control_can_be_bound(wheel, part):  # noqa: F811
    held = {**{i: (1 << i - 1).to_bytes(3, "little") for i in range(1, 17)}, **{17 + i: bytes([0, 0, 0x10 << i]) for i in range(4)}}
    own = {34: "VIEW", 35: "MENU", 36: "SHARE", 37: "GUIDE"}
    for name, number in CONTROLS.items():
        if name in ("none", "select") or number % 4 != part:
            continue
        for bound in (False, True):
            bind(wheel, *([Bind(name, "button_101")] if bound else []))
            wheel.b.held = {own[number]} if number in own else set()
            dials = {21: (0, -1), 22: (0, 1), 23: (-1, 0), 24: (1, 0)}.get(number, (0, 0))
            panel = 1 << number - 25 if 25 <= number <= 33 else 0
            for i in range(20):
                if i % 5 == 0:
                    from test_main_firmware import radio_frame, rim_block
                    wheel.b.serial(5, motor_status(panel=panel.to_bytes(2, "little") + bytes(3)))
                    wheel.b.serial(3, radio_frame(rim_block(held.get(number, NONE), dials if i == 0 else (0, 0))))
                wheel.b.run(1)
            game, got = wheel.game(), names(wheel)
            label = name.upper().replace("_LEFT", "-").replace("_RIGHT", "+")
            if bound:
                assert game == {SPARE_1} and got == {f"#{SPARE_1}"}, name
            elif number in range(17, 21):
                assert race_reports.decode_controls(wheel.b.report()).hat == name
            else:
                assert got == {{"E2-": "#297", "E2+": "#298"}.get(label, label)}, name
            wheel.b.held = set()
            wheel.run(105)                       # longer than a dial rests
            assert wheel.game() == set(), name


def test_each_dial_click_is_a_separate_key_press(wheel):  # noqa: F811
    bind(wheel, Bind("e1_right", "volume_up"), Bind("e1_left", "volume_down"))
    came = packets(wheel, 200, dials=(4, 0))       # the rim says so eight times (EV-245); it is one click
    assert [c for _, c in came] == [VOLUME_UP, 0]
    assert came[1][0] - came[0][0] >= 15 and wheel.game() == set()
    wheel.run(10, dials=(-1, 0))
    assert media(wheel) == VOLUME_DOWN
    wheel.run(60)
    assert media(wheel) == 0
    wheel.run(50)
    spin = [c for _ in range(4) for _, c in packets(wheel, 105, dials=(100, 0))]
    assert spin == [VOLUME_UP, 0] * 4


def test_media_keys_get_through_while_the_wheel_moves(wheel):  # noqa: F811
    bind(wheel, Bind("y", "play_pause"))
    others = []
    came = packets(wheel, 80, Y, others)
    assert [c for _, c in came] == [PLAY] and came[0][0] < 12
    assert len(others) > 30


def test_a_computer_that_connects_again_hears_about_a_held_key(wheel):  # noqa: F811
    bind(wheel, Bind("y", "mute")).run(20, Y)
    while packet := wheel.b.packet(1):
        wheel.run(3, Y)
    wheel.b.istr |= 0x800
    wheel.run(10, Y)
    wheel.b.istr |= 0x1000
    assert [c for _, c in packets(wheel, 20, Y)] == [MUTE]


def test_a_toggle_bind_lasts_while_the_switch_is_on(wheel):  # noqa: F811
    bind(wheel, Bind("t1", "button_101"))
    for level, want in ((1, {SPARE_1}), (0, set())):
        for _ in range(30):
            wheel.b.feed(motor_status(panel=bytes([level, 0, 0, 0, 0])))
        assert wheel.game() == want


def test_the_power_button_taps_only_when_asked_to(wheel):  # noqa: F811
    bind(wheel, power_tap="button_101")
    wheel.b.held.add("POWER")
    wheel.run(100)
    assert wheel.game() == set()
    wheel.b.held.clear()
    wheel.run(20)
    assert wheel.game() == {SPARE_1}
    wheel.run(60)
    assert wheel.game() == set() and wheel.b.level(0x40010800, 8)


# -- screen mode ----------------------------------------------------------------------------


def test_a_short_press_of_select_keeps_its_job(wheel):  # noqa: F811
    wheel.run(100, SELECT)
    assert not names(wheel)
    wheel.run(15)
    assert names(wheel) == {"SELECT"} and wheel.panel.page == DASH
    wheel.run(60)
    assert not names(wheel)
    bind(wheel, Bind("select", "mute")).run(20, SELECT).run(10)
    assert media(wheel) == MUTE and not names(wheel)
    wheel.run(60).screen()
    assert wheel.panel.page == FORCE and media(wheel) == 0


def test_double_press(wheel):  # noqa: F811
    jobs = ScreenJobs(next="x")
    bind(wheel, ways=Ways(Way(), Way("select", jobs)))
    wheel.run(60, SELECT).run(100)
    assert not names(wheel) and wheel.panel.page == DASH  # a second press could still come
    wheel.run(60, SELECT).run(20)
    assert wheel.panel.page == FORCE and not names(wheel)
    wheel.press(X)
    assert wheel.panel.page == SPRING  # with its own controls
    wheel.run(60, SELECT).run(100).run(60, SELECT).run(20)
    assert wheel.panel.page == DASH
    wheel.run(60, SELECT).run(290)
    assert not names(wheel)
    wheel.run(20)
    assert names(wheel) == {"SELECT"}
    wheel.run(100).run(330, SELECT)
    assert names(wheel) == {"SELECT"}  # held: clearly not a double press
    wheel.run(10)
    assert not names(wheel)


def flick(wheel, level, ms=30, buttons=NONE):
    from test_main_firmware import radio_frame, rim_block
    for i in range(ms):
        if i % 5 == 0:
            wheel.b.serial(5, motor_status(panel=bytes([level, 0, 0, 0, 0])))
            wheel.b.serial(3, radio_frame(rim_block(buttons)))
        wheel.b.run(1)
        for _, frame in wheel.b.written:
            wheel.b.serial(6, wheel.panel.take(frame))
        wheel.b.written.clear()


def test_a_toggle_switch_is_followed(wheel):  # noqa: F811
    bind(wheel, ways=Ways(toggle=Way("t2")))
    flick(wheel, 2)
    assert wheel.panel.page == FORCE and wheel.game() == set()
    flick(wheel, 0)
    assert wheel.panel.page == DASH
    flick(wheel, 2)
    flick(wheel, 2, 15, B)
    flick(wheel, 2)
    assert wheel.panel.page == DASH  # Back leaves, and it stays closed until the next flick
    flick(wheel, 0)
    flick(wheel, 2)
    assert wheel.panel.page == FORCE
    flick(wheel, 1 | 2, 8)
    assert names(wheel) == {"T1"}  # the other switches still belong to the game


def test_binds_pause_while_the_screen_has_their_control(wheel):  # noqa: F811
    bind(wheel, Bind("down", "button_101"), Bind("a", "button_102", "mute"))
    wheel.run(10, DOWN)
    assert wheel.game() == {SPARE_1}
    wheel.run(10).screen()
    for buttons in (DOWN, A):
        seen = []
        wheel.run(12, buttons, each=lambda i: seen.append((wheel.game(), media(wheel))))
        assert seen == [(set(), 0)] * 12  # not for a moment
        wheel.run(70)
        assert wheel.game() == set()
    assert wheel.panel.page == SPRING
    wheel.run(20, RIGHT).run(20, A).run(20).run(20, A)
    wheel.run(20, bytes([0x80 | 1, 0, 0]))
    wheel.run(500, bytes([0x80 | 1, 0, 0]))
    assert wheel.panel.page == DASH and wheel.game() == set()
    wheel.run(20, A).run(20)  # still held from before, so letting go is no press
    assert wheel.game() == set()
    wheel.run(20, A).run(10)
    assert wheel.game() == {SPARE_2}


def test_a_press_cut_off_by_the_screen_never_comes_back(wheel):  # noqa: F811
    bind(wheel, Bind("a", "button_102", "mute"))
    wheel.run(20, A)
    wheel.screen(bytes([0x80 | 1, 0, 0]))
    assert wheel.panel.page == FORCE
    wheel.screen()
    seen = []
    wheel.run(60, each=lambda i: seen.append((wheel.game(), media(wheel))))
    assert wheel.panel.page == DASH and seen == [(set(), 0)] * 60


def test_new_settings_let_go_of_everything(wheel):  # noqa: F811
    bind(wheel, Bind("y", "button_101"))
    wheel.run(10, Y)
    assert wheel.game() == {SPARE_1}
    assert wheel.write(replace(Settings(), binds=(Bind("y", "button_102"),)))
    wheel.run(20, Y)
    assert wheel.game() == set()  # pressed for the old job
    wheel.run(10).run(10, Y)
    assert wheel.game() == {SPARE_2}
