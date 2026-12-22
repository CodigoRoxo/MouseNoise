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
    just_below = 0.49999999999999994  # math.nextafter(0.5, 0.0), que só existe no Python 3.9+
    assert lround(just_below) == 0
    assert lround(-just_below) == 0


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


def _recorder(**kw):
    """Mouse que grava os eventos em vez de tocar no cursor de verdade."""
    log = []
    backend = CallbackBackend(move=lambda x, y: log.append(("move", x, y)),
                              press=lambda b: log.append(("down", b)),
                              release=lambda b: log.append(("up", b)))
    return Mouse(backend, profile="fast", seed=1, **kw), log


def test_click_and_drag_event_order():
    m, log = _recorder()
    m.click(120, 80, button="right")
    assert log[-3:] == [("move", 120, 80), ("down", "right"), ("up", "right")]
    log.clear()
    m.drag_to(10, 10)
    assert log[0] == ("down", "left") and log[-2:] == [("move", 10, 10), ("up", "left")]
    log.clear()
    m.click()
    assert log == [("down", "left"), ("up", "left")]


def test_click_with_only_one_coordinate_is_an_error():
    m, log = _recorder()
    with pytest.raises(ValueError):
        m.click(300)
    assert log == []


@pytest.mark.parametrize("action", [lambda m: m.click(), lambda m: m.drag_to(200, 200)])
def test_button_is_released_when_interrupted(action, monkeypatch):
    def interrupt(_):
        raise KeyboardInterrupt

    m, log = _recorder()
    monkeypatch.setattr("mousenoise.mouse.time.sleep", interrupt)
    with pytest.raises(KeyboardInterrupt):
        action(m)
    assert log[0] == ("down", "left") and log[-1] == ("up", "left")


def test_invalid_drag_never_presses_the_button():
    m, log = _recorder()
    with pytest.raises(ValueError):
        m.drag_to(200, 200, speed=-1)
    assert log == []


def test_constructor_mistakes_fail_early():
    with pytest.raises(TypeError):
        Mouse("natural")
    with pytest.raises(ValueError):
        Mouse(CallbackBackend(move=lambda x, y: None), profile="natrual")


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_non_finite_values_are_rejected(bad):
    with pytest.raises(ValueError):
        generate_path((0, 0), (bad, 5))
    with pytest.raises(ValueError):
        generate_path((bad, 0), (5, 5))
    with pytest.raises(ValueError):
        generate_path((0, 0), (500, 5), speed=bad)


def test_overshoot_respects_max_duration():
    p = PROFILES["natural"].with_(max_duration=0.5, overshoot_chance=1.0)
    for seed in range(50):
        assert generate_path((0, 0), (1500, 700), p, seed)[-1].t <= 0.5 + 1e-9


def test_play_is_evenly_spaced():
    # time.sleep() do Windows antes do Python 3.11 soltava os pontos em rajadas (<1 ms).
    import time

    from mousenoise import play
    times = []
    play(generate_path((0, 0), (1200, 300), "robotic", 1),
         CallbackBackend(move=lambda x, y: times.append(time.perf_counter())))
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert sum(g < 0.001 for g in gaps) < len(gaps) * 0.2


@pytest.mark.skipif(sys.platform != "win32", reason="só Windows")
def test_win32_backend_calls():
    from mousenoise import Win32Backend

    class FakeUser32:
        def __init__(self):
            self.calls = []

        def __getattr__(self, name):
            return lambda *a: self.calls.append((name, *a))

    b = Win32Backend()
    b._u = fake = FakeUser32()
    b.move(5, 6)
    b.move_relative(-3, 4)
    b.press("right")
    b.release("right")
    assert fake.calls == [("SetCursorPos", 5, 6), ("mouse_event", 0x0001, -3, 4, 0, 0),
                          ("mouse_event", 0x0008, 0, 0, 0, 0), ("mouse_event", 0x0010, 0, 0, 0, 0)]
    with pytest.raises(ValueError):
        b.press("esquerdo")
