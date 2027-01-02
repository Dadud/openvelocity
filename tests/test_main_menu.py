"""Menus, the display and saved settings of our own main-chip firmware, on the simulated wheel."""
from dataclasses import replace
import random
import zlib

import pytest

from openvelocity import settings as fmt
from openvelocity.settings import Bind, ScreenJobs, Settings, Way, Ways
from openvelocity.thumb_sim import ThumbSim
from test_main_firmware import (BASE, DISPLAY_RX, LOG, SAVED, Board, PowerCut, bits, board, image,  # noqa: F401
                                motor_status, radio_frame, ready, rim_block, stock_main)

UP, RIGHT, DOWN, LEFT = (bytes([0, 0, 0x10 << i]) for i in range(4))
SELECT, A, B, NONE = b"\x80\0\0", b"\x01\0\0", b"\x02\0\0", bytes(3)
DASH, FORCE, SPRING, DAMPER, SMOOTHING, ROTATION, PROFILE, BRIGHTNESS = 7, 50, 51, 53, 49, 16, 10, 26
MENU = [FORCE, SPRING, DAMPER, SMOOTHING, ROTATION, PROFILE, BRIGHTNESS]
VALUE = {FORCE: 0x1468, SPRING: 0x1469, DAMPER: 0x146A, SMOOTHING: 0x1467, ROTATION: 0x1355, BRIGHTNESS: 0x1386}


class Panel:
    """The display's side of the link: variables, and the few system registers we use."""

    def __init__(self, turned=1):
        self.vp, self.turned, self.answers = {}, turned, True
        self.page = self.light = None
        self.setups = 0

    def take(self, frame):
        assert frame[:2] == b"\x5a\xa5" and frame[2] == len(frame) - 3
        command, at, data = frame[3], int.from_bytes(frame[4:6], "big"), frame[6:]
        if command == 0x83:
            assert (at, data) == (0x80, b"\2")
            return b"\x5a\xa5\x08\x83\x00\x80\x02\0\0\0" + bytes([0x28 | self.turned])
        assert command == 0x82
        if at == 0x80:
            assert data == b"\x5a\0\0\x29"
            self.turned, self.setups = 1, self.setups + 1
        elif at == 0x84:
            assert data[:3] == b"\x5a\x01\0" and len(data) == 4
            self.page = data[3]
        elif at == 0x82:
            assert len(data) == 1
            self.light = data[0]
        else:
            # One value, or the ten lights in one go: a write may hold several words in a row (DWIN's guide, and the two at 0x80).
            assert (len(data) == 2 and 0x1000 <= at < 0x1500) or (at, len(data)) == (0x1035, 20)
            for i in range(0, len(data), 2):
                self.vp[at + i // 2] = int.from_bytes(data[i:i + 2], "big")
        return b"\x5a\xa5\x03\x82\x4f\x4b"  # "OK"


class Wheel:
    """Everything connected, with a person at the rim."""

    def __init__(self, b: Board, panel=None):
        self.b, self.panel = b, panel or Panel()
        self.settings, self.times = [], []
        self.position = 0

    def run(self, ms=30, buttons=NONE, dials=(0, 0), each=lambda i: None):
        """Hold these buttons. A dial's movement comes in eight messages, as the real rim's program sends it (EV-245). `each` is called every millisecond."""
        for i in range(ms):
            if i % 5 == 0:
                self.b.serial(5, motor_status(self.position))
                self.b.serial(3, radio_frame(rim_block(buttons, dials)))
                if i == 35:
                    dials = (0, 0)
            self.b.run(1)
            for at, frame in self.b.written:
                self.times.append(at)
                answer = self.panel.take(frame) if self.panel.answers else b""
                self.b.serial(DISPLAY_RX, answer)
            self.b.written.clear()
            self.settings += [f for _, f in self.b.sent if f[:2] == b"\x45\x01"]
            self.b.sent.clear()
            each(i)
        return self

    def press(self, *presses):
        for buttons in presses:
            self.run(10, buttons).run(10)
        return self.run(20)

    def screen(self, by=SELECT):
        """Long press: open the wheel's screen, or leave it."""
        at = self.b.symbols["openers"]
        self.run(20, by)
        now = self.b.word(at)
        assert now >> 16 & 255 == 1 and 5 <= now & 0xFFFF <= 25  # waiting to see how long it gets
        self.b.poke(at, now & ~0xFFFF | 495)
        return self.run(15, by).run(30)

    def turn(self, clicks):
        """One click after the other, as fast as our program takes them."""
        for _ in range(abs(clicks)):
            self.run(105, dials=(0, 4 if clicks > 0 else -4))
        return self

    def goto(self, page):
        for _ in MENU:
            if self.panel.page == page:
                return self
            self.press(DOWN)
        raise AssertionError(page)

    def read(self):
        answer = self.b.request(0xA1, 1, 0x034F, 0, 113)
        assert len(answer) == 113 and answer[0] == fmt.REPORT_ID
        return fmt.decode(answer[1:])

    def write(self, data):
        if isinstance(data, Settings):
            data = data.encode()
        return self.b.request(0x21, 9, 0x034F, 0, 1 + len(data), b"\x4f" + data) == b""

    def skip(self, timer, expected, to):
        """Move one of the firmware's timers on, after checking that it was running."""
        at = next(v for name, v in self.b.symbols.items() if name.split(".")[0] == timer)
        assert expected[0] <= self.b.word(at) <= expected[1], (timer, self.b.word(at))
        self.b.poke(at, to)
        return self

    def settle(self):
        """Skip the slow rise of the strengths, after checking that nothing overshoots."""
        sent, p = self.settings[-1], self.read().profiles[self.read().active]
        assert sent[7] <= p.force and sent[9] <= p.damper and sent[10] <= p.spring
        level = next(v for name, v in self.b.symbols.items() if name.split(".")[0] == "level")
        for i in range(3):
            self.b.poke(level + 4 * i, 100)
        return self.run(40)

    def save(self):
        self.skip("wait", (1, 2000), 1).b.run(80)

    def game(self):
        report = self.b.report()
        return bits(report) | ({"hat"} if report[15] else set())


@pytest.fixture
def wheel(ready):  # noqa: F811
    return Wheel(ready).run(260).settle()


def record(number, settings, spoil=False):
    body = b"OV\0\0" + number.to_bytes(4, "little") + settings.encode() + bytes(4)
    return body + (zlib.crc32(body) ^ spoil).to_bytes(4, "little")


def flash(*records, page=0):
    log = [bytearray(b"\xff" * 0x800) for _ in LOG]
    data = b"".join(records)
    log[page][:len(data)] = data
    return log


# -- the display ----------------------------------------------------------------------------


def test_dash_is_filled_in_before_it_is_shown(ready):  # noqa: F811
    w = Wheel(ready)
    while w.panel.page is None:
        w.run(1)
    text = {at: value.to_bytes(2, "big") for at, value in w.panel.vp.items()}
    assert text[0x1305] + text[0x1306] == b"25%\xff" and text[0x130D] + text[0x130E] == b"OPEN"
    assert text[0x1004] == text[0x1335] == b"1\xff" and (w.panel.vp[0x130B], w.panel.vp[0x130C]) == (0, 900)  # one number of 32 bits (EV-247)
    assert w.panel.page == DASH and w.panel.setups == 0
    w.run(60)
    assert w.panel.light == 100
    assert min(b - a for a, b in zip(w.times, w.times[1:])) >= 5


def test_dash_follows_the_controls(wheel):
    assert [wheel.panel.vp[a] for a in range(0x1311, 0x1316)] == [2146, 62, 62, 62, 62]
    wheel.b.serial(5, motor_status(-99_999, pedals=(0xFFFF, 0x8000, 0)))
    wheel.position = -99_999
    for _ in range(60):
        wheel.b.serial(5, motor_status(-99_999, pedals=(0xFFFF, 0x8000, 0)))
        wheel.b.run(1)
        for _, frame in wheel.b.written:
            wheel.panel.take(frame)
        wheel.b.written.clear()
    assert [wheel.panel.vp[a] for a in range(0x1311, 0x1316)] == [2192, 62, 111, 161, 62]


def test_a_turned_picture_is_put_right(ready):  # noqa: F811
    w = Wheel(ready, Panel(turned=0)).run(40).skip("ask_in", (400, 500), 1).run(220)
    assert w.panel.setups == 1 and w.panel.page == DASH


def test_a_display_that_stays_turned_is_used_anyway(ready):  # noqa: F811
    panel = Panel(turned=0)
    take = panel.take
    panel.take = lambda f: (take(f), setattr(panel, "turned", 0))[0]
    w = Wheel(ready, panel).run(30)
    for _ in range(5):
        assert panel.page is None
        w.skip("ask_in", (400, 500), 1).run(30)
    w.run(200)
    assert panel.setups == 5 and panel.page == DASH
    assert w.read() == Settings()


def test_without_a_display_every_control_is_the_games(ready):  # noqa: F811
    panel = Panel()
    panel.answers = False
    w = Wheel(ready, panel).run(100)
    w.run(20, SELECT)
    assert 53 * 8 + 6 not in w.game() and w.b.report()[53] & 0x40
    w.run(20)
    w.run(20, DOWN)
    assert "hat" in w.game() and panel.page is None and not panel.vp


def test_a_display_that_restarts_gets_everything_again(wheel):
    wheel.screen()
    assert wheel.panel.page == FORCE
    wheel.panel.answers = False
    wheel.run(600).run(20, DOWN)
    assert "hat" not in wheel.game()  # one missed answer is nothing
    wheel.skip("silent", (550, 1200), 2990).run(40, DOWN)
    assert "hat" not in wheel.game()  # the menu closed, but this press belonged to it
    wheel.run(20).run(20, DOWN)
    assert "hat" in wheel.game()  # nothing to look at, so the game has it
    old, wheel.panel = wheel.panel, Panel()
    wheel.skip("ask_in", (1, 500), 1).run(260)
    assert wheel.panel.page == DASH and wheel.panel.vp == old.vp and wheel.panel.light == 100


def test_noise_from_the_display_is_harmless(wheel):
    rng = random.Random(5)
    for _ in range(40):
        wheel.b.serial(DISPLAY_RX, rng.randbytes(rng.randrange(60)))
        wheel.b.serial(DISPLAY_RX, b"\x5a\xa5\x08\x83\x00\x80"[:rng.randrange(7)])
        wheel.run(5)
    wheel.panel.setups = 0
    wheel.skip("ask_in", (1, 500), 1).run(40).screen()
    assert wheel.panel.page == FORCE and wheel.read() == Settings()
    wheel.panel.answers = False
    wheel.run(60).skip("silent", (50, 1200), 700)
    wheel.b.serial(DISPLAY_RX, b"\x5a\x5a\xa5\xff" + b"\x5a\xa5\x08\x83\x00\x80\x02\0\0\0\x29")
    wheel.run(10).skip("silent", (0, 10), 0)  # an answer right behind noise still counts


# -- menus ----------------------------------------------------------------------------------


def test_a_long_press_opens_and_closes_and_the_menu_goes_round(wheel):
    seen = []
    wheel.screen()
    for _ in range(len(MENU) + 1):
        seen.append(wheel.panel.page)
        wheel.press(DOWN)
    assert seen == MENU + [FORCE]
    wheel.press(UP, UP)
    assert wheel.panel.page == BRIGHTNESS
    wheel.screen()
    assert wheel.panel.page == DASH
    wheel.screen()  # comes back to where it was
    assert wheel.panel.page == BRIGHTNESS
    wheel.press(B)
    assert wheel.panel.page == DASH
    wheel.press(B)
    assert wheel.panel.page == DASH and wheel.read() == Settings()


def test_accept_keeps_a_change_and_back_undoes_it(wheel):
    def force():
        return wheel.panel.page, wheel.read().profiles[0].force

    wheel.screen().press(RIGHT, RIGHT)
    assert force() == (FORCE, 27)
    wheel.press(B)
    assert force() == (FORCE, 25)  # undone, and still there
    wheel.press(RIGHT, A, RIGHT, B)
    assert force() == (FORCE, 26)  # back to what was accepted
    wheel.press(RIGHT, DOWN, UP, B)
    assert force() == (DASH, 27)  # moving on keeps a change too, so there was nothing to undo
    wheel.screen().goto(PROFILE).turn(2)
    assert wheel.read().active == 2
    wheel.press(B)
    assert wheel.read().active == 0 and wheel.panel.page == PROFILE
    wheel.turn(1)
    assert wheel.write(replace(Settings(), active=3))  # the computer has the last word
    wheel.press(B)
    assert wheel.read().active == 3 and wheel.panel.page == DASH


def test_the_game_sees_nothing_while_the_menu_is_open(wheel):
    def seen(buttons, dials=(0, 0)):
        wheel.run(12, buttons, dials)
        report = wheel.b.report()
        found = wheel.game(), report[49:54]
        wheel.run(60)
        return found

    quiet = set(), bytes(5)
    assert seen(DOWN)[0] == {"hat"} and seen(B) != quiet and seen(NONE, (0, 1)) != quiet
    wheel.screen()
    assert wheel.panel.page == FORCE
    assert [seen(b) for b in (UP, RIGHT, DOWN, LEFT, A)] == [quiet] * 5
    assert seen(NONE, (0, 1)) == seen(NONE, (0, -1)) == quiet
    for i in range(2, 16):  # everything else still works; SELECT counts when it is let go
        if i != 7:
            assert seen((1 << i).to_bytes(3, "little")) != quiet, i
    assert seen(NONE, (1, 0)) != quiet
    assert seen(A) == seen(B) == quiet and wheel.panel.page == DASH
    assert seen(B) != quiet and seen(LEFT)[0] == {"hat"}


def test_a_held_button_never_becomes_half_a_press(wheel):
    both = bytes([0x80, 0, 0x40])
    wheel.run(20, DOWN)
    assert "hat" in wheel.game()
    wheel.screen(both)
    assert "hat" not in wheel.game() and wheel.panel.page == FORCE  # and it didn't move the menu
    wheel.run(20, both)
    at = wheel.b.symbols["openers"]
    wheel.b.poke(at, wheel.b.word(at) & ~0xFFFF | 495)
    wheel.run(40, both).run(40, DOWN)
    assert wheel.panel.page == DASH and "hat" not in wheel.game()
    wheel.run(20)
    wheel.run(20, DOWN)
    assert "hat" in wheel.game()


@pytest.mark.parametrize("page,field,low,high,step,at", [
    (FORCE, "force", 0, 100, 1, 7), (SPRING, "spring", 0, 100, 1, 10), (DAMPER, "damper", 0, 100, 1, 9),
    (SMOOTHING, "smoothing", 0, 100, 1, 8), (ROTATION, "rotation", 90, 2600, 10, 4)])
def test_changing_a_setting_reaches_the_motor_chip(wheel, page, field, low, high, step, at):
    wheel.screen().goto(page)
    now = getattr(wheel.read().profiles[0], field)
    for start, turn, want in ((None, -3, now - 3 * step), (None, 2, now - step), (low + step, -2, low), (None, 1, low + step),
                              (high - step, 2, high), (None, -1, high - step)):
        if start is not None:
            assert wheel.write(Settings().with_profile(0, **{field: start}))
        wheel.turn(turn)
        if want is not None:
            got = wheel.settle().read()
            assert getattr(got.profiles[0], field) == want == wheel.panel.vp[VALUE[page]]
            assert got == Settings().with_profile(0, **{field: want})
            sent = wheel.settings[-1]
            assert (int.from_bytes(sent[4:6], "little") if field == "rotation" else sent[at]) == (want or field == "smoothing")   # 0 never goes out as smoothing (EV-393)
    assert int.from_bytes(b"".join(wheel.panel.vp[a].to_bytes(2, "big") for a in (0x1305, 0x1306)), "big") == \
        int.from_bytes(f"{wheel.read().profiles[0].force}%".encode().ljust(4, b"\xff"), "big")


def test_brightness_and_profiles(wheel):
    wheel.screen().goto(BRIGHTNESS).turn(-2)
    assert (wheel.panel.light, wheel.panel.vp[0x1386], wheel.read().brightness) == (80, 8, 80)
    wheel.turn(-9)
    assert wheel.panel.light == 10  # never black
    wheel.goto(PROFILE).turn(1)
    assert wheel.panel.vp[0x1335] == wheel.panel.vp[0x1004] == 0x32FF and wheel.panel.vp[0x1336] == 209
    wheel.goto(FORCE).turn(15)
    got = wheel.read()
    assert got.active == 1 and [p.force for p in got.profiles] == [25, 40, 25, 25]
    assert wheel.settle().settings[-1][7] == 40
    wheel.goto(PROFILE).turn(-1)
    assert wheel.settings[-1][7] == 25 and wheel.panel.vp[0x1468] == 25
    wheel.turn(4)
    assert wheel.read().active == 3


def test_left_and_right_repeat_when_held(wheel):
    wheel.screen().press(RIGHT, RIGHT, LEFT)
    assert wheel.read().profiles[0].force == 26
    wheel.run(390, RIGHT)
    assert wheel.read().profiles[0].force == 27
    wheel.run(620, RIGHT)
    assert 36 <= wheel.read().profiles[0].force <= 38
    wheel.run(20)
    wheel.run(700, bytes([0, 0, 0xA0]))  # both at once
    assert 36 <= wheel.read().profiles[0].force <= 38


def test_a_smaller_rotation_pushes_back_gently(wheel):
    wheel.position = 18_000
    wheel.b.poke(wheel.b.symbols["aligned_ms"], 60_000)
    wheel.run(60)
    assert wheel.settings[-1][2:4] == bytes(2)
    assert wheel.write(Settings().with_profile(0, rotation=600))
    wheel.run(60)
    gentle = int.from_bytes(wheel.settings[-1][2:4], "little", signed=True)
    wheel.skip("new_limit_ms", (2900, 3000), 50).run(120)
    full = int.from_bytes(wheel.settings[-1][2:4], "little", signed=True)
    assert (gentle, full) == (-3166, -9500)


def test_other_controls_can_run_the_menu(wheel):
    jobs = ScreenJobs(previous="e1_left", next="e1_right", less="none", more="none", accept="view", back="none")
    assert wheel.write(replace(Settings(), ways=Ways(Way("x", jobs))))
    wheel.run(20, SELECT)
    assert wheel.b.report()[53] & 0x40 and wheel.panel.page == DASH
    wheel.run(20).screen(b"\x04\0\0")
    assert wheel.panel.page == FORCE
    wheel.run(105, dials=(1, 0))
    assert wheel.panel.page == SPRING
    wheel.run(105, dials=(-1, 0)).run(105, dials=(-1, 0))
    assert wheel.panel.page == BRIGHTNESS
    wheel.b.held.add("VIEW")
    wheel.run(20, RIGHT)
    assert wheel.game() == {"hat"}
    assert wheel.write(replace(Settings(), ways=Ways(Way("none", jobs))))
    wheel.run(30)
    assert wheel.panel.page == DASH  # no way to close it, so it closes


# -- settings from the computer -------------------------------------------------------------


def test_settings_over_usb(wheel):
    assert wheel.read() == Settings()
    new = replace(Settings(), active=2, brightness=40).with_profile(2, force=60, spring=10, damper=5, smoothing=80, rotation=540)
    assert wheel.write(new) and wheel.read() == new
    wheel.settings.clear()
    wheel.run(200)
    force, damper = [f[7] for f in wheel.settings], [f[9] for f in wheel.settings]
    assert force == list(range(force[0], force[0] + len(force))) and 25 <= force[0] <= 27  # up slowly
    assert set(damper[1:]) == {5}  # down at once
    wheel.settle()
    assert wheel.settings[-1][4:11] == bytes([540 & 255, 540 >> 8, 0, 60, 80, 5, 10])
    assert wheel.panel.light == 40 and wheel.panel.vp[0x130C] == 540
    good = new.encode()
    for at, value in ((0, 1), (0, 0), (1, 4), (2, 9), (2, 101), (3, 125), (3, 255), (4, 21), (4, 25), (5, 8), (5, 25), (5, 38),
                      (13, 8), (22, 8), (22, 30), (31, 1), (34, 101), (35, 101), (36, 101), (37, 101), (38, 2), (39, 1),
                      (33, 11), (41, 11), (62, 2), (63, 1), (64, 38), (65, 5), (66, 5)):
        bad = bytearray(good)
        bad[at] = value
        assert not wheel.write(bytes(bad)) and wheel.read() == new, (at, value)
        with pytest.raises(fmt.SettingsError):
            fmt.decode(bytes(bad))
    assert not wheel.write(good[:-1]) and wheel.write(good + bytes(10)) and wheel.read() == new


def test_wheel_and_package_agree_on_what_is_allowed(wheel):
    rng = random.Random(9)
    base = replace(Settings(), ways=Ways(double=Way("x"), toggle=Way("t2")),
                   binds=(Bind("y", "usual", "mute"), Bind("e1_left", "volume_down"), Bind("t1", "button_101")))
    accepted = 0
    for _ in range(250):
        data = bytearray(base.encode())
        for _ in range(rng.choice((1, 1, 2))):
            at = rng.choice((rng.randrange(112), rng.randrange(32), rng.randrange(64, 76)))
            data[at] = rng.choice((0, 1, 3, 4, 8, 17, 21, 25, 26, 30, 37, 38, 100, 124, 125, 129, 134, 135, 255, rng.randrange(256)))
        try:
            want = fmt.decode(bytes(data))
        except fmt.SettingsError:
            want = None
        assert wheel.write(bytes(data)) == (want is not None), data.hex()
        accepted += want is not None
        if want:
            assert wheel.read() == want
    assert 40 < accepted < 210
    for at, size, low, high in ((2, 1, 10, 100), (32, 2, 90, 2600), (34, 1, 0, 100), (56, 2, 90, 2600)):
        for value, fine in ((low - 1, False), (low, True), (high, True), (high + 1, False)):
            data = bytearray(Settings().encode())
            data[at:at + size] = (value % 256 ** size).to_bytes(size, "little")
            assert wheel.write(bytes(data)) == fine, (at, value)


# -- saving ---------------------------------------------------------------------------------


def restart(b, image, **options):  # noqa: F811
    return Wheel(board(image, saved=bytes(b.page), log=b.log, **options).connect())


def test_a_change_is_saved_after_a_pause(wheel, image):  # noqa: F811
    stock_page = bytes(wheel.b.page)
    wheel.screen().turn(5)
    wheel.run(100)
    assert wheel.b.log == flash()
    wheel.skip("wait", (1750, 1950), 50).run(150)
    want = Settings().with_profile(0, force=30)
    assert wheel.b.log == flash(record(0, want))
    assert restart(wheel.b, image).read() == want
    wheel.screen().turn(3)  # the menu is closed
    wheel.skip("wait", (0, 0), 0).run(80)
    assert wheel.b.log == flash(record(0, want))  # nothing changed, nothing written
    assert wheel.b.erased == [] and bytes(wheel.b.page) == stock_page


def test_switching_off_saves_first(wheel):
    from test_main_firmware import Restarted, skip_checks
    b = wheel.b
    wheel.screen().turn(5)
    b.held.add("POWER")
    wheel.run(30)
    skip_checks(b, "power_low", 2998)
    b.until(lambda: not b.level(0x40010800, 8))
    b.held.clear()
    with pytest.raises(Restarted):
        b.until(lambda: False)
    assert wheel.b.log == flash(record(0, Settings().with_profile(0, force=30)))


def test_a_power_cut_loses_one_save_at_most(ready, image):  # noqa: F811
    old, new = Settings().with_profile(0, force=40), Settings().with_profile(0, force=60)
    for writes in (0, 1, 2, 3, 9, 20, 36, 62, 63, 64):
        b = board(image, log=flash(record(7, old))).connect()
        w = Wheel(b)
        assert w.read() == old and w.write(new)
        b.power_cut = writes
        if writes < 64:
            with pytest.raises(PowerCut):
                w.save()
        else:
            w.save()
        again = restart(b, image)
        assert again.read() == (new if writes == 64 else old), writes
        # and the next save works
        assert again.write(replace(new, brightness=50))
        again.save()
        assert restart(again.b, image).read() == replace(new, brightness=50), writes


def test_the_log_goes_round_and_erases_only_its_own_pages(image):  # noqa: F811
    full = [record(n, Settings(brightness=10 + n)) for n in range(16)]
    for page in (0, 1):
        log = flash(*full, page=page)
        log[1 - page][:] = flash(*(record(0, Settings()) for n in range(3)))[0]
        w = Wheel(board(image, log=log).connect())
        assert w.read().brightness == 25
        assert w.b.erased == [LOG[1 - page]]  # at power-on, before the motor has power
        for n in range(3):
            assert w.write(Settings(brightness=60 + n))
            w.save()
        assert len(w.b.erased) == 1 and w.b.log[1 - page][:384] == b"".join(
            record(16 + n, Settings(brightness=60 + n)) for n in range(3))
        assert restart(w.b, image).read().brightness == 62


def test_numbers_may_wrap_around(image):  # noqa: F811
    log = flash(record(2**32 - 1, Settings(brightness=20)), record(0, Settings(brightness=30)))
    w = Wheel(board(image, log=log).connect())
    assert w.read().brightness == 30


def test_a_page_that_is_not_ours_is_never_touched(image):  # noqa: F811
    log = [bytearray(random.Random(4).randbytes(0x800)) for _ in LOG]
    before = [bytes(page) for page in log]
    w = Wheel(board(image, log=log).connect())
    assert w.read() == Settings() and w.write(Settings(brightness=50))
    w.save()
    assert w.read().brightness == 50 and [bytes(p) for p in w.b.log] == before and w.b.erased == []


def test_damaged_and_impossible_records_are_skipped(image):  # noqa: F811
    bad = record(9, Settings(brightness=50))
    impossible = bytearray(record(10, Settings())[:-4])
    impossible[8 + 2] = 200
    impossible += zlib.crc32(impossible).to_bytes(4, "little")
    log = flash(record(3, Settings(brightness=30)), bad[:40] + b"\xff" * 88, record(9, Settings(), spoil=True), impossible)
    w = Wheel(board(image, log=log).connect())
    assert w.read().brightness == 30
    assert w.write(Settings(brightness=70))
    w.save()
    assert w.b.log[0][512:640] == record(4, Settings(brightness=70))


# -- against stock --------------------------------------------------------------------------


def stock_message(program, routine, *args, ram=()):
    """The message a stock routine puts in its display queue."""
    sim, out = ThumbSim(program, BASE), []
    load, store = sim.read, sim.write
    sim.read = lambda a, n: sum(load(a + i, 1) << 8 * i for i in range(n))
    sim.write = lambda a, n, v: [store(a + i, 1, v >> 8 * i & 0xFF) for i in range(n)]
    for at, size, value in ram:
        sim.write(at, size, value)
    sim.stubs[0x0801E51C] = lambda s: out.append(bytes(s.read(s.r[0] + i, 1) for i in range(s.r[1]))) or 0
    for skipped in (0x08026566, 0x08014E08):
        sim.stubs[skipped] = lambda s: 0
    sim.call(routine, *args)
    return out


def test_same_display_messages_as_stock(ready, stock_main):  # noqa: F811
    log = []
    w = Wheel(ready, Panel(turned=0))
    take = w.panel.take
    w.panel.take = lambda f: (log.append(f), take(f))[1]
    w.run(40).skip("ask_in", (400, 500), 1).run(220).screen()
    assert w.panel.page == FORCE
    assert stock_message(stock_main, 0x080254B6)[0] in log          # picture direction
    assert stock_message(stock_main, 0x08025614, FORCE)[0] in log   # change of page
    assert stock_message(stock_main, 0x080255F6, 100)[0] in log     # brightness
    for page, variable, size in ((FORCE, 0x20002D44, 1), (SPRING, 0x20002D45, 1), (ROTATION, 0x20002C90, 2)):
        w.goto(page).turn(2)
        now = w.panel.vp[VALUE[page]]
        step = 10 if page == ROTATION else 1
        before = [(0x20002C17, 1, page), (variable, size, now - 2 * step), (0x20002C91 + 1, 2, 0xFFFF)]
        before = before[:2]
        assert stock_message(stock_main, 0x08025E66, 2, ram=before)[-1] in log, page
