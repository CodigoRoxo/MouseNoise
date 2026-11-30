import math
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "python"))

from mousenoise import PROFILES, CallbackBackend, Mouse, Rng, generate_path  # noqa: E402


def test_rng_known_values():
    # Vetores de referência do SplitMix64 (seed 0) — qualquer port deve bater.
    r = Rng(0)
    assert r.next_u64() == 0xE220A8397B1DCDAF
    assert r.next_u64() == 0x6E789E6AA1B965F4


@pytest.mark.parametrize("prof", sorted(PROFILES))
@pytest.mark.parametrize("seed", range(30))
def test_ends_exactly_and_time_monotonic(prof, seed):
    pts = generate_path((10, 20), (1500, 700), prof, seed)
    assert (pts[0].x, pts[0].y) == (10, 20)
    assert (pts[-1].x, pts[-1].y) == (1500, 700)
    assert all(b.t > a.t for a, b in zip(pts, pts[1:]))


def test_deterministic_with_seed():
    assert generate_path((0, 0), (500, 500), seed=7) == generate_path((0, 0), (500, 500), seed=7)
    assert generate_path((0, 0), (500, 500), seed=7) != generate_path((0, 0), (500, 500), seed=8)


def test_stays_near_straight_line():
    for seed in range(50):
        pts = generate_path((0, 0), (1000, 0), seed=seed)
        assert max(abs(p.y) for p in pts) < 0.3 * 1000


def test_longer_distance_takes_longer():
    short = generate_path((0, 0), (50, 0), "robotic", 1)[-1].t
    long = generate_path((0, 0), (1500, 0), "robotic", 1)[-1].t
    assert long > short


def test_zero_distance():
    assert len(generate_path((5, 5), (5, 5), seed=1)) == 1


def test_mouse_with_callback_backend():
    moves = []
    m = Mouse(CallbackBackend(lambda x, y: moves.append((x, y)),
                              position=lambda: (0, 0)), profile="fast", seed=1)
    m.move_to(200, 100)
    assert moves[-1] == (200, 100)
    assert len(moves) > 5
    assert not any(math.isnan(x) for xy in moves for x in xy)


def test_speed_scales_duration():
    base = generate_path((0, 0), (800, 0), "natural", 5)[-1].t
    fast = generate_path((0, 0), (800, 0), "natural", 5, speed=2.0)[-1].t
    assert fast == pytest.approx(base / 2, rel=0.02)


def test_small_targets_take_longer():
    big = generate_path((0, 0), (800, 0), "natural", 5, target_width=100)[-1].t
    small = generate_path((0, 0), (800, 0), "natural", 5, target_width=4)[-1].t
    assert small > big


def test_deltas_sum_to_destination():
    from mousenoise import to_deltas
    for seed in range(40):
        pts = generate_path((0, 0), (-433, 271), "fast", seed)
        d = to_deltas(pts)
        assert (sum(x for x, _, _ in d), sum(y for _, y, _ in d)) == (-433, 271)
        assert all((x, y) != (0, 0) for x, y, _ in d)


def test_move_by_relative_mode():
    deltas = []
    m = Mouse(CallbackBackend(move=lambda x, y: None, position=lambda: (500, 500),
                              move_relative=lambda dx, dy: deltas.append((dx, dy))),
              profile="fast", seed=3, relative=True)
    m.move_by(120, -40, target_width=10, speed=3)
    assert (sum(d[0] for d in deltas), sum(d[1] for d in deltas)) == (120, -40)


def test_lround_half_edge_cases():
    from mousenoise.path import lround
    assert lround(0.5) == 1
    assert lround(-0.5) == -1
    assert lround(math.nextafter(0.5, 0.0)) == 0
    assert lround(-math.nextafter(0.5, 0.0)) == 0


def test_mouse_seed_starts_at_given_value_and_multiplies_speed():
    m = Mouse(CallbackBackend(move=lambda x, y: None, position=lambda: (0, 0)),
              profile=PROFILES["natural"].with_(speed=2.0), seed=42)
    p = m.path_to(800, 0, speed=0.5)
    expected = generate_path((0, 0), (800, 0), "natural", seed=42, speed=1.0)
    assert p == expected


def test_callback_backend_relative_updates_last_and_requires_fn():
    cb = CallbackBackend(move=lambda x, y: None)
    with pytest.raises(NotImplementedError):
        cb.move_relative(1, 2)

    cb2 = CallbackBackend(move=lambda x, y: None, move_relative=lambda dx, dy: None)
    cb2.move_relative(10, -5)
    assert cb2.position() == (10, -5)


def test_invalid_profile_and_params():
    from mousenoise import get_profile
    with pytest.raises(ValueError):
        get_profile("inexistente")
    with pytest.raises(ValueError):
        generate_path((0, 0), (100, 0), PROFILES["natural"].with_(speed=0.0))
    with pytest.raises(ValueError):
        generate_path((0, 0), (100, 0), PROFILES["natural"].with_(sample_rate=-10.0))
    with pytest.raises(ValueError):
        generate_path((0, 0), (100, 0), PROFILES["natural"].with_(timing_jitter=1.0))
