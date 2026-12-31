"""Wire bytes, motor-controller safety and fault handling of the offline update model."""
import pytest

from openvelocity.updater_sim import (
    BLOCK_DATA, ENTER_BOOT_PACKET, ENTRY_WIPE, MAIN, MIN_PACKAGE_LEN, MOTOR, PANEL, RADIO, TAGS,
    BootDevice, PackageError, SimulationError, StockPackage, UpdateSession, boot_packet_block,
    boot_packet_enter, boot_packet_erase, boot_packet_finish, check_packets, safe_plan, stock_plan)


def make_package(variant: str = "pc", **edits: int) -> StockPackage:
    """A fake package with the stock geometry. Keyword arguments flip a byte in a part."""
    body = bytearray((i * 13 + 5) % 255 for i in range(0x6E218))
    for name, offset in edits.items():
        body[{"radio": 0, "motor": 0x2C000, "panel": 0x39000, "main": 0x48000}[name] + offset] ^= 1
    return StockPackage(bytes(body), variant)


STOCK = make_package()
PATCHED = make_package(main=0xA17E)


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
    device = BootDevice(PATCHED)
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
    device = BootDevice(STOCK)
    UpdateSession(device, packets).run()
    assert device.runs(PATCHED) and device.touched == {PANEL, MAIN}


@pytest.mark.parametrize("tags", [(MOTOR, MAIN), (RADIO, MAIN), (PANEL,), (MAIN, PANEL), (), (MAIN, MAIN)])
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
    assert allowed == {0x80, 0x81, 0x83, 0xB0, 0xB1}
    assert _refused(ENTER_BOOT_PACKET) and _refused(b"") and _refused(bytes((2, 0x81, 0)))


def _refused(packet: bytes) -> bool:
    try:
        check_packets([packet])
    except PackageError:
        return True
    return False


# -- what goes wrong ----------------------------------------------------------------------

def test_entering_update_mode_damages_the_main_program():
    device = BootDevice(STOCK)
    UpdateSession(device, []).enter()
    assert bytes(device.flash[MAIN][ENTRY_WIPE[0]:]) == b"\xff" * (len(STOCK.part(MAIN)) - ENTRY_WIPE[0])
    device.feed(boot_packet_finish())
    assert device.state == "normal" and not device.runs(STOCK)  # it starts, but broken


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
    careless = BootDevice(STOCK)
    UpdateSession(careless, packets).run(lose=50, wait_for_replies=False)
    assert careless.state == "normal" and not careless.runs(PATCHED)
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
