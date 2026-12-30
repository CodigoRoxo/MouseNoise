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
    bursts = []
    for _ in range(6):  # com a máquina ocupada uma ou outra tentativa sai ruim; o defeito era em todas
        times = []
        play(generate_path((0, 0), (1200, 300), "robotic", 1),
             CallbackBackend(move=lambda x, y: times.append(time.perf_counter())))
        gaps = [b - a for a, b in zip(times, times[1:])]
        bursts.append(sum(g < 0.001 for g in gaps) / len(gaps))
        if bursts[-1] < 0.2:
            return
    raise AssertionError(bursts)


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


def test_style_per_line_block_and_base():
    m, _ = _recorder()
    base = PROFILES["fast"]
    assert m._style() == base
    assert m._style("precise") == PROFILES["precise"]
    assert m._style(tremor_px=0) == base.with_(tremor_px=0)

    with m.using("precise", speed=0.5):
        assert m._style() == PROFILES["precise"].with_(speed=0.5)
        assert m._style(speed=2.0).speed == 1.0          # speed multiplica
        assert m._style("lazy") == PROFILES["lazy"]      # a linha vence o bloco
        with m.using(tremor_px=0):                       # bloco dentro de bloco soma
            assert m._style() == PROFILES["precise"].with_(speed=0.5, tremor_px=0)
        m.profile = "lazy"                               # ex.: tecla trocou a base no meio do bloco
        assert m._style() == PROFILES["precise"].with_(speed=0.5)
    assert m._style() == PROFILES["lazy"]


def test_style_reaches_the_movement():
    m, log = _recorder()
    m.move_to(300, 0, profile="robotic", speed=3)
    assert {y for _, _, y in log} == {0}                 # robotic: linha reta
    slow = m.path_to(900, 400, profile="precise")[-1].t
    assert slow > m.path_to(900, 400)[-1].t


def test_block_ends_after_an_error():
    m, _ = _recorder()
    with pytest.raises(RuntimeError):
        with m.using("precise"):
            raise RuntimeError
    assert m._style() == PROFILES["fast"]


def test_style_mistakes_fail_before_moving():
    m, log = _recorder()
    for bad in [dict(tremr_px=1), dict(profile="precisse"), dict(speed=0)]:
        with pytest.raises((TypeError, ValueError)):
            m.move_to(100, 100, **bad)
        with pytest.raises((TypeError, ValueError)):
            m.click(100, 100, **bad)
        with pytest.raises((TypeError, ValueError)):
            with m.using(**bad):
                pass
    with pytest.raises(ValueError):
        m.profile = "precisse"
    assert log == []


def test_base_accepts_loose_fields_and_custom_named_profile():
    cb = CallbackBackend(move=lambda x, y: None)
    assert Mouse(cb, profile="precise", tremor_px=0, speed=2).profile == \
        PROFILES["precise"].with_(tremor_px=0, speed=2.0)
    PROFILES["meu"] = PROFILES["natural"].with_(arc_strength=0.3)
    try:
        assert Mouse(cb, profile="meu").profile.arc_strength == 0.3
    finally:
        del PROFILES["meu"]


def test_undershoot_stops_short_then_finishes():
    p = PROFILES["robotic"].with_(undershoot_chance=1.0, undershoot_min=0.05, undershoot_max=0.05)
    pts = generate_path((0, 0), (1000, 0), p, seed=1)
    assert (pts[-1].x, pts[-1].y) == (1000, 0)
    assert max(q.x for q in pts) <= 1000 + 1e-9          # nunca passa do alvo
    left = [1000 - q.x for q in pts]
    plain = generate_path((0, 0), (1000, 0), p.with_(undershoot_chance=0.0), seed=1)
    assert pts[-1].t > plain[-1].t                       # a correção leva um tempo a mais
    assert sum(5 < d < 60 for d in left) > sum(5 < 1000 - q.x < 60 for q in plain)


@pytest.mark.parametrize("kind", ["overshoot_chance", "undershoot_chance"])
@pytest.mark.parametrize("speed", [1, 4])
def test_correction_blends_smoothly(kind, speed):
    p = PROFILES["natural"].with_(overshoot_chance=0.0, undershoot_chance=0.0, tremor_px=0.0, speed=speed)
    p = p.with_(**{kind: 1.0})
    for seed in range(40):
        pts = generate_path((0, 0), (900, 200), p, seed)
        assert (pts[-1].x, pts[-1].y) == (900, 200)
        assert all(b.t > a.t for a, b in zip(pts, pts[1:]))
        if kind == "overshoot_chance":
            continue  # para voltar, o cursor precisa mesmo quase parar
        # Quem parou antes emenda na correção sem congelar no meio do caminho.
        step = [math.hypot(b.x - a.x, b.y - a.y) / (b.t - a.t) for a, b in zip(pts, pts[1:])]
        far = [v for v, q in zip(step, pts) if math.hypot(q.x - 900, q.y - 200) > 12 and q.t > pts[-1].t * 0.3]
        assert min(far) > 0.01 * max(step)


def test_end_spread_stays_inside_the_target():
    p = PROFILES["natural"].with_(end_spread=1.0)
    ends = [generate_path((0, 0), (600, 300), p, seed, target_width=40)[-1] for seed in range(400)]
    assert all(abs(e.x - 600) <= 20 and abs(e.y - 300) <= 20 for e in ends)
    assert len({(round(e.x), round(e.y)) for e in ends}) > 100
    assert abs(sum(e.x for e in ends) / len(ends) - 600) < 2


def test_human_pace():
    # Estudos com mouse (ISO 9241-9) raramente passam de 5 bits/s em média.
    for prof, low, high in [("precise", 3.0, 4.5), ("natural", 4.0, 5.2), ("fast", 5.5, 7.0), ("lazy", 2.4, 3.6)]:
        d, w = 800, 20
        times = [generate_path((0, 0), (d, 0), prof, s, target_width=w)[-1].t for s in range(200)]
        bits = math.log2(d / w + 1) / (sum(times) / len(times))
        assert low < bits < high, (prof, bits)


def test_click_timing_varies_and_follows_the_profile(monkeypatch):
    waits = []
    monkeypatch.setattr(Mouse, "_pause", lambda self, a, b: waits.append(self._timing.uniform(a, b)))
    m, _ = _recorder()
    for _ in range(30):
        m.click()
    p = PROFILES["fast"]
    assert all(p.click_hold_min <= w <= p.click_hold_max for w in waits)
    assert len(set(waits)) > 20
    waits.clear()
    m.click(profile="robotic")
    assert waits == [0.07]


def _mean_deviation(prof, speed, **changes):
    """Desvio máximo médio em relação à reta, em px, num movimento de 800 px."""
    p = PROFILES[prof].with_(speed=speed, **changes)
    paths = [generate_path((0, 0), (800, 0), p, s) for s in range(50)]
    return sum(max(abs(q.y) for q in pts) for pts in paths) / len(paths)


@pytest.mark.parametrize("prof", ["natural", "precise", "fast", "lazy"])
def test_faster_is_straighter_but_never_a_perfect_line(prof):
    slow, normal, quick, very = (_mean_deviation(prof, s) for s in (0.5, 1, 2, 4))
    assert slow > normal > quick > very > 1.0
    assert quick < 0.75 * normal


def test_speed_straightness_zero_only_changes_time():
    assert _mean_deviation("natural", 3, speed_straightness=0) == \
        pytest.approx(_mean_deviation("natural", 1, speed_straightness=0), rel=0.05)


def test_fast_profile_is_straighter_than_natural():
    assert _mean_deviation("fast", 1) < _mean_deviation("natural", 1)


def test_very_fast_movement_keeps_a_human_velocity_curve():
    # Mesmo a 4x: acelera, tem um pico e freia; não sai em velocidade constante.
    for seed in range(40):
        pts = generate_path((0, 0), (1200, 300), "fast", seed, speed=4)
        v = [math.hypot(b.x - a.x, b.y - a.y) / (b.t - a.t) for a, b in zip(pts, pts[1:])]
        assert v[0] < 0.35 * max(v) and v[-1] < 0.35 * max(v)
