"""The simulated rim chip without the stock program, which `test_vwheel_stock` runs."""
from __future__ import annotations

import pytest

from openvelocity.vwheel.ch32 import ADC, DMA, FLASH, GPIO, PAD_LEFT, PAD_RIGHT, PINS, RAM, RCC, TIM3, TIM4, RimChip
from openvelocity.vwheel.world import MS, Unmodelled, World


@pytest.fixture
def chip():
    c = RimChip(World(), (0xA001).to_bytes(2, "little").ljust(0x400, b"\0"), bytes(range(8)))  # waits for ever
    c.power()
    return c


def test_it_waits_where_it_starts(chip):
    chip.world.run(MS)
    assert chip.pc == FLASH and not chip.world.missing and not chip.world.misuse


def test_a_pressed_button_pulls_only_its_own_pin(chip):
    def pins():
        return {(name, n) for i, name in enumerate("ABCDE") for n in range(16) if not chip.read(GPIO + 0x400 * i + 8, 4) >> n & 1}
    assert pins() == set() and len(set(PINS.values())) == len(PINS) == 20
    chip.pressed = {PINS["up"], PINS["5.0"]}
    assert pins() == {("D", 2), ("A", 15)}


def test_the_crystal_is_multiplied_into_the_clock(chip):
    for times, hz in ((7, 72_000_000), (15, 144_000_000)):
        chip.write(RCC + 4, 4, times << 18 | 2)
        assert chip.hz == hz and chip.read(RCC + 4, 4) >> 2 & 3 == 2


def test_a_dial_counts_up_to_its_limit_and_backwards_through_zero(chip):
    chip.write(TIM3 + 0x2C, 4, 99)
    chip.write(TIM4 + 0x2C, 4, 99)
    chip.counts = [103, -1]
    assert (chip.read(TIM3 + 0x24, 4), chip.read(TIM4 + 0x24, 4)) == (3, 99)


def test_the_paddles_fill_as_many_places_as_the_program_asks_for(chip):
    chip.pads = {PAD_LEFT: 1111, PAD_RIGHT: 2222}
    for i in range(8):
        chip.write(RAM + 2 * i, 2, 9)
    chip.write(ADC + 0x2C, 4, 1 << 20)                      # two channels in turn
    chip.write(ADC + 0x34, 4, PAD_RIGHT | PAD_LEFT << 5)
    chip.write(ADC + 8, 4, 1)
    chip.write(DMA + 0xC, 4, 6)
    chip.write(DMA + 0x14, 4, RAM)
    chip.world.run(2 * MS)
    assert chip.read(RAM, 2) == 9                           # nothing moves before it is switched on
    chip.write(DMA + 8, 4, 1)
    chip.world.run(4 * MS)
    assert [chip.read(RAM + 2 * i, 2) for i in range(8)] == [2222, 1111] * 3 + [9, 9]


def test_a_register_nobody_modelled_is_reported(chip):
    with pytest.raises(Unmodelled):
        chip.read(0x40015000, 4)
    with pytest.raises(Unmodelled):
        chip.write(0x40015000, 4, 1)
