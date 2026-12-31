"""The simulated motor chip. These need the private stock file and are skipped without it."""
from pathlib import Path

import pytest

from openvelocity.config import resolve_archive
from openvelocity.motor_bench import FULL, PART, MotorBench, identify, kerb_hit


@pytest.fixture(scope="module")
def program():
    path = Path(resolve_archive()) / "firmware" / "VelocityOneTuner_Firmware.bin"
    if not path.exists():
        pytest.skip("no private stock firmware configured")
    return path.read_bytes()[PART]


def test_unknown_programs_are_refused():
    with pytest.raises(ValueError, match="not a motor program"):
        identify(bytes(64))


def test_kerb_after_a_straight(program):
    hit = kerb_hit(program, straight=100, idle_ms=1200, hit_ms=60)
    assert hit.relaxed and hit.before == 0  # 1.9.2 drops the last 1.3% of force
    assert hit.asked[0] > 0.8 * FULL        # and then asks for most of it in one pass
    assert max(hit.target) <= FULL and hit.rise_ms < 15


def test_the_relax_feature_adds_almost_nothing_to_the_jump(program):
    """The same hit just before and just after the feature lets go of the force."""
    awake, relaxed = (kerb_hit(program, straight=100, idle_ms=ms, hit_ms=20) for ms in (400, 1200))
    assert not awake.relaxed and relaxed.relaxed
    assert 0 <= relaxed.jump - awake.jump <= 0.02 * FULL


def test_only_a_ramp_longer_than_the_refresh_helps(program):
    jumps = [kerb_hit(program, ramp_ms=ms, idle_ms=20, hit_ms=70).jump for ms in (0, 10, 50)]
    assert jumps[0] > 0.8 * FULL and jumps[1] > 0.5 * FULL and jumps[2] < 0.35 * FULL


def test_game_force_is_refreshed_every_tenth_millisecond(program):
    bench = MotorBench(program)
    bench.level(10_000)
    asked = [bench.tick() for _ in range(20)]
    assert all(len(set(asked[i:i + 5])) == 1 for i in range(0, 20, 5)) and len(set(asked)) == 4


def test_half_force_is_not_lost(program):
    """The unlabeled older build turns exactly half force into none. 1.9.2 does not."""
    bench = MotorBench(program)
    for level in (4999, 5000, 5001, -5000):
        bench.level(level)
        assert abs(bench.effect_sum()) > 0.4


def test_a_wall_that_turns_the_force_round_is_the_hardest_hit(program):
    more, back = (kerb_hit(program, straight=6000, kerb=k, idle_ms=100, hit_ms=30) for k in (10_000, -10_000))
    assert more.jump < 0.25 * FULL and back.jump > 1.4 * FULL
    assert min(back.target) >= -FULL
