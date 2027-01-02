"""Wire bytes, motor-controller safety and fault handling of the offline update model."""
import pytest

from openvelocity.updater_sim import (
    AGAIN, BLOCK_DATA, BUTTONS, DONE, ENTER_BOOT_PACKET, ENTRY_WIPE, MAIN, MIN_PACKAGE_LEN, MOTOR, OPEN, PANEL,
    RADIO, TAGS, BootDevice, Loader, PackageError, SimulationError, StockPackage, UpdateSession,
    boot_packet_block, boot_packet_enter, boot_packet_erase, boot_packet_finish, check_packets, explore,
    safe_plan, stock_plan, with_main)


def make_package(variant: str = "pc", **edits: int) -> StockPackage:
    """A fake package with the stock geometry. Keyword arguments flip a byte in a part."""
    body = bytearray((i * 13 + 5) % 255 for i in range(0x6E218))
    for name, offset in edits.items():
        body[{"radio": 0, "motor": 0x2C000, "panel": 0x39000, "main": 0x48000}[name] + offset] ^= 1
    return StockPackage(bytes(body), variant)


STOCK = make_package()
PATCHED = make_package(main=0xA17E)


def wheel(installed: StockPackage, *others: StockPackage, **options) -> BootDevice:
    device = BootDevice(installed, **options)
    for package in others:
        device.learn(package)
    return device


def test_wire_packets_match_the_tuner():
    assert boot_packet_enter() == bytes.fromhex("6764")
    assert [boot_packet_erase(t).hex() for t in TAGS] == ["01c100", "01a100", "01b100", "018100"]
    assert boot_packet_finish() == bytes.fromhex("018300")
    data = bytes(range(56))
    assert boot_packet_block(0x80, 0x102, data) == bytes.fromhex("0180380201") + data + b"\xff" * 3
    assert boot_packet_block(0x80, 1, b"\x07") == bytes.fromhex("018038010007") + b"\xff" * 58


def test_packages_and_blocks_are_validated():
    with pytest.raises(PackageError):
        StockPackage(b"\x00" * (MIN_PACKAGE_LEN - 1))
    with pytest.raises(PackageError):
        StockPackage(STOCK.data, "xbox360")
    with pytest.raises(PackageError):
        boot_packet_block(MAIN, 0, b"\x00" * (BLOCK_DATA + 1))
    with pytest.raises(PackageError):
        boot_packet_block(MAIN, 0x10000, b"\x00")


def test_stock_sequence_restores_every_chip():
    device = wheel(PATCHED, STOCK)
    UpdateSession(device, stock_plan(STOCK)).run()
    assert device.runs(STOCK) and device.touched == set(TAGS)


def test_boot_mode_needs_the_running_program_to_allow_it():
    with pytest.raises(SimulationError, match="not armed"):
        BootDevice(STOCK).feed(ENTER_BOOT_PACKET)


# -- our own plans ----------------------------------------------------------------------

def test_our_update_never_names_the_motor_or_radio():
    packets = safe_plan(PATCHED, STOCK, (PANEL, MAIN))
    motor_and_radio = {t + n for t in (MOTOR, RADIO) for n in range(4)}
    assert not {p[1] for p in packets} & motor_and_radio
    device = wheel(STOCK, PATCHED)
    UpdateSession(device, packets).run()
    assert device.runs(PATCHED) and device.touched == {PANEL, MAIN}


@pytest.mark.parametrize("tags", [(MOTOR, MAIN), (RADIO, MOTOR, MAIN), (PANEL, RADIO, MAIN), (RADIO,), (PANEL,), (MAIN, PANEL), (), (MAIN, MAIN)])
def test_unsafe_plans_are_refused(tags):
    with pytest.raises(PackageError):
        safe_plan(PATCHED, STOCK, tags)


@pytest.mark.parametrize("part", ["radio", "motor", "panel"])
def test_a_package_that_changes_an_unwritten_chip_is_refused(part):
    with pytest.raises(PackageError, match="does not write"):
        safe_plan(make_package(**{part: 9}), STOCK, (MAIN,))


def test_wrong_variant_is_refused():
    with pytest.raises(PackageError, match="variant"):
        safe_plan(make_package("ps5"), STOCK, (MAIN,))


def test_every_possible_command_byte_is_filtered():
    allowed = {c for c in range(256) for p in (bytes((1, c, 0)), bytes((1, c, 56)) + b"\x00" * 61)
               if not _refused(p)}
    assert allowed == {0x80, 0x81, 0x83, 0xB0, 0xB1, 0xC0, 0xC1}   # never the motor's 0xA0 and 0xA1
    assert _refused(ENTER_BOOT_PACKET) and _refused(b"") and _refused(bytes((2, 0x81, 0)))


def _refused(packet: bytes) -> bool:
    try:
        check_packets([packet])
    except PackageError:
        return True
    return False


# -- what goes wrong ----------------------------------------------------------------------

def test_entering_update_mode_only_damages_the_console_program():
    device = BootDevice(STOCK)
    UpdateSession(device, []).enter()
    device.feed(boot_packet_finish())
    assert device.runs(STOCK)
    console = BootDevice(make_package("ps5"))
    UpdateSession(console, []).enter()
    assert bytes(console.flash[MAIN][slice(*ENTRY_WIPE)]) == b"\xff" * (ENTRY_WIPE[1] - ENTRY_WIPE[0])
    console.feed(boot_packet_finish())
    assert console.state == "stuck"


def test_disconnect_anywhere_can_be_resumed_and_reverted():
    packets = safe_plan(PATCHED, STOCK, (MAIN,))
    for stop in (0, 1, len(packets) // 2, len(packets) - 2):
        device = BootDevice(STOCK)
        with pytest.raises(ConnectionError):
            UpdateSession(device, packets).run(disconnect_after=stop)
        device.power_cycle()
        assert device.state == "boot"
        UpdateSession(device, safe_plan(STOCK, STOCK, (MAIN,))).run()
        assert device.runs(STOCK)


def test_a_lost_block_goes_unnoticed_unless_replies_are_checked():
    packets = safe_plan(PATCHED, STOCK, (MAIN,))
    careless = wheel(STOCK, PATCHED)
    UpdateSession(careless, packets).run(lose=50, wait_for_replies=False)
    assert careless.state == "stuck"
    careful = BootDevice(STOCK)
    with pytest.raises(SimulationError, match="no reply"):
        UpdateSession(careful, packets).run(lose=50)
    assert careful.state == "boot"


def test_model_refuses_unknown_packets_and_double_writes():
    device = BootDevice(STOCK)
    with pytest.raises(SimulationError, match="not in update mode"):
        device.feed(boot_packet_erase(MAIN))
    UpdateSession(device, []).enter()
    with pytest.raises(SimulationError, match="unknown packet"):
        device.feed(bytes((1, 0xD0, 0)))
    with pytest.raises(SimulationError, match="not erased"):
        device.feed(boot_packet_block(PANEL, 0, b"\x00" * 56))


# -- every fault, for every guess about the loader ------------------------------------------

OURS = bytes((i * 7 + 3) % 251 for i in range(15_328))
OPEN_FIRMWARE = with_main(STOCK, OURS)
FORGETS = Loader(keeps_note=False, buttons=False)


def ends(new, old, loader, **options):
    return {fault: set(found) for fault, found in explore(new, old, loader, self_check=(OURS,), **options).items()}


@pytest.mark.parametrize("new,old", [(OPEN_FIRMWARE, STOCK), (STOCK, OPEN_FIRMWARE), (PATCHED, STOCK)])
def test_a_loader_like_the_pedals_one_survives_any_power_cut(new, old):
    for buttons in (True, False):
        found = ends(new, old, Loader(buttons=buttons))
        assert found["no fault"] == {DONE} and found["power cut"] == {AGAIN}


def test_power_cuts_when_the_loader_forgets():
    ours = explore(OPEN_FIRMWARE, STOCK, FORGETS, self_check=(OURS,))["power cut"]
    assert ours[OPEN] == 26 and ours[AGAIN] > 500  # only until our self-check has arrived
    back = explore(STOCK, OPEN_FIRMWARE, FORGETS, self_check=(OURS,))["power cut"]
    assert back[OPEN] > 5000  # stock doesn't check itself
    assert OPEN not in ends(STOCK, OPEN_FIRMWARE, Loader(keeps_note=False))["power cut"]  # holding View would do


def test_first_block_last_only_helps_if_numbers_count():
    helped = explore(STOCK, OPEN_FIRMWARE, FORGETS, first_block_last=True, self_check=(OURS,))
    assert helped["power cut"][OPEN] == 1 and set(helped["no fault"]) == {DONE}
    for numbered in (True, False):
        assert ends(OPEN_FIRMWARE, STOCK, Loader(by_number=numbered))["no fault"] == {DONE}
    assert ends(OPEN_FIRMWARE, STOCK, Loader(by_number=False), first_block_last=True)["no fault"] == {BUTTONS}


def test_our_program_notices_nearly_every_lost_block():
    lost = explore(OPEN_FIRMWARE, STOCK, Loader(buttons=False), self_check=(OURS,))["lost packet"]
    assert lost[OPEN] == 12 and sum(lost.values()) == 274
    without = explore(OPEN_FIRMWARE, STOCK, Loader(buttons=False))["lost packet"]
    assert without[OPEN] == 273


def test_the_sweep_agrees_with_a_real_session():
    """The sweep takes shortcuts. Play some of the same faults packet by packet."""
    packets = safe_plan(OPEN_FIRMWARE, STOCK, (MAIN,))
    for loader in (Loader(), FORGETS):
        for stop in (0, 1, 5, 13, 14, 200, len(packets) - 2):
            device = wheel(STOCK, OPEN_FIRMWARE, loader=loader, self_check=(OURS,))
            with pytest.raises(ConnectionError):
                UpdateSession(device, packets).run(disconnect_after=stop)
            device.power_cycle()
            stuck = loader is FORGETS and 1 <= stop < 13
            finished = loader is FORGETS and stop == len(packets) - 2
            assert device.state == ("stuck" if stuck else "normal" if finished else "boot"), stop
            if device.state == "boot":
                UpdateSession(device, safe_plan(STOCK, STOCK, (MAIN,))).run()
                assert device.runs(STOCK)


def test_a_loader_that_never_answers_is_noticed_before_any_block():
    device = BootDevice(STOCK, Loader(replies=False))
    with pytest.raises(SimulationError, match="no reply to packet 0"):
        UpdateSession(device, safe_plan(PATCHED, STOCK, (MAIN,))).run()
    device.power_cycle()
    assert device.state == "boot"


def test_a_panel_cut_off_halfway_can_always_be_sent_again():
    panel = make_package(panel=9)
    packets = safe_plan(panel, STOCK, (PANEL, MAIN))
    device = wheel(STOCK, panel, loader=FORGETS)
    with pytest.raises(ConnectionError):
        UpdateSession(device, packets).run(disconnect_after=100)
    device.power_cycle()
    assert device.state == "normal" and not device.runs(STOCK)  # the main program still runs
    UpdateSession(device, packets).run()
    assert device.runs(panel)
