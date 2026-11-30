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


def test_tracker_preserves_momentum_and_predicts_future_point():
    from mousenoise import Tracker
    tr = Tracker((100, 300), "natural", seed=42)
    dt = 1.0 / tr.profile.sample_rate
    gx, gy = 900.0, 250.0
    for _ in range(24):
        tr.step((gx, gy), dt)
    vx_before, vy_before = tr.vx, tr.vy
    assert vx_before > 1000.0

    # Alvo passa a se mover: velocidade não cai para zero e o ponto futuro avança à frente do alvo
    for _ in range(30):
        gx += 400.0 * dt
        gy += 250.0 * dt
        tr.step((gx, gy), dt)
    assert tr.vx > 500.0
    aim_x, aim_y = tr.predicted_target()
    assert aim_x > gx and aim_y > gy

    # Alvo para: tracker converge e estabiliza exatamente no ponto final
    for _ in range(120):
        pt = tr.step((gx, gy), dt)
    assert tr.settled()
    assert (pt.x, pt.y) == (gx, gy)


def test_tracker_step_by_decouples_cursor_motion():
    from mousenoise import Tracker
    tr = Tracker((0, 0), "fast", seed=7)
    dt = 1.0 / tr.profile.sample_rate
    target_world = [300.0, -150.0]
    total_dx, total_dy = 0, 0
    for step in range(160):
        if 20 <= step < 70:
            target_world[0] += 200.0 * dt
            target_world[1] -= 100.0 * dt
        offset = (target_world[0] - tr.x, target_world[1] - tr.y)
        dx, dy, _ = tr.step_by(offset, dt)
        total_dx += dx
        total_dy += dy
    assert tr.settled()
    assert (total_dx, total_dy) == (round(target_world[0]), round(target_world[1]))


def test_mouse_follow_and_follow_by():
    moves = []
    m = Mouse(CallbackBackend(move=lambda x, y: moves.append((x, y)), position=lambda: (0, 0)),
              profile="fast", seed=1)
    steps = iter([(200, 100)] * 25 + [(260, 140)] * 35 + [None])
    m.follow(lambda: next(steps))
    assert len(moves) > 5

    deltas = []
    m_rel = Mouse(CallbackBackend(move=lambda x, y: None, move_relative=lambda dx, dy: deltas.append((dx, dy))),
                  profile="fast", seed=1, relative=True)
    rem = [120.0, -60.0]
    count = [0]

    def offset_fn():
        if count[0] >= 40:
            return None
        count[0] += 1
        ox = rem[0] - sum(d[0] for d in deltas)
        oy = rem[1] - sum(d[1] for d in deltas)
        return (ox, oy)

    m_rel.follow_by(offset_fn)
    assert len(deltas) > 5


def test_tracker_initial_velocity_continuity():
    from mousenoise import Tracker
    tr_rest = Tracker((0, 0), "natural", seed=10, initial_velocity=(0.0, 0.0))
    tr_moving = Tracker((0, 0), "natural", seed=10, initial_velocity=(1200.0, -300.0))
    p_rest = tr_rest.step((400, 0), 0.008)
    p_moving = tr_moving.step((400, 0), 0.008)
    assert p_moving.x > p_rest.x + 5.0
    assert p_moving.y < p_rest.y


def test_tracker_combined_drift_and_anti_flicker():
    from mousenoise import HandMonitor, Tracker
    tr = Tracker((0, 0), "natural", seed=12)
    total_dx, total_dy = 0, 0
    for _ in range(100):
        dx, dy, _ = tr.step_by((200.0 - tr.x, 50.0 - tr.y), 0.008, drift=(0.0, 100.0))
        total_dx += dx
        total_dy += dy
    # O alvo estava em (200, 50) e o drift puxou +100 px/s por 0.8s (+80 px em Y) => total ~ (200, 130)
    assert abs(total_dx - 200) <= 2
    assert abs(total_dy - 130) <= 2

    hm = HandMonitor(reference_px_per_sec=1000.0)
    for i in range(1, 20):
        hm.observe_position((i * 16.0, 0.0), 0.008)  # 2000 px/s
    assert hm.velocity()[0] > 1500.0
    assert hm.speed_multiplier() > 1.3
