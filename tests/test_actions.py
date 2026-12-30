"""Duração fixa, pontos de passagem, rolagem, cliques, caixa e stop(). Nunca toca no mouse de verdade."""

import math
import pathlib
import sys
import threading
import time
import types

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "python"))

from mousenoise import (PROFILES, CallbackBackend, Mouse, MovementStopped, generate_path,  # noqa: E402
                        generate_path_through, generate_scroll, point_in_box)

NAMES = sorted(PROFILES)
MENU = [(100, 100), (300, 100), (300, 260), (520, 260)]


def recorder(profile="fast", **kw):
    log = []
    backend = CallbackBackend(move=lambda x, y: log.append(("move", x, y)),
                              press=lambda b: log.append(("down", b)),
                              release=lambda b: log.append(("up", b)),
                              scroll=lambda dx, dy: log.append(("scroll", dx, dy)))
    return Mouse(backend, profile=profile, seed=1, **{"speed": 6, **kw}), log


def speeds(pts):
    return [math.hypot(b.x - a.x, b.y - a.y) / (b.t - a.t) for a, b in zip(pts, pts[1:])]


# ------------------------------------------------------------------ duração fixa

@pytest.mark.parametrize("prof", NAMES)
@pytest.mark.parametrize("duration", [0.05, 0.4, 4.0])
def test_duration_is_exact(prof, duration):
    p = PROFILES[prof].with_(settle_time=0.0)
    for seed in range(25):
        for pts in (generate_path((0, 0), (900, 300), p, seed, duration=duration),
                    generate_path_through(MENU, p, seed, duration=duration)):
            assert pts[-1].t == pytest.approx(duration, abs=1e-9)
            assert all(b.t > a.t for a, b in zip(pts, pts[1:]))


def test_shorter_duration_is_straighter():
    def deviation(d):
        return sum(max(abs(q.y) for q in generate_path((0, 0), (800, 0), "natural", s, duration=d))
                   for s in range(60))
    assert deviation(0.25) < deviation(0.8) < deviation(2.0)


def test_duration_per_line_block_and_base():
    m, _ = recorder(speed=1)
    assert m.path_to(500, 0, duration=0.3)[-1].t == pytest.approx(0.3)
    with m.using(duration=0.6):
        assert m.path_to(500, 0)[-1].t == pytest.approx(0.6)
        assert m.path_to(500, 0, speed=2)[-1].t == pytest.approx(0.3)    # a linha acelera o bloco
        assert m.path_to(500, 0, duration=0.2)[-1].t == pytest.approx(0.2)
        assert m._style(duration=0) == PROFILES["fast"]                   # 0 volta ao automático
    m, _ = recorder(speed=3)
    assert m.path_to(500, 0, duration=0.4)[-1].t == pytest.approx(0.4)    # não é afetada pela base


def test_duration_mistakes_fail_before_moving():
    m, log = recorder()
    for bad in [dict(duration=-1), dict(duration=math.nan), dict(duration=1, speed=2)]:
        with pytest.raises(ValueError):
            m.click(300, 300, **bad)
        with pytest.raises(ValueError):
            generate_path((0, 0), (9, 9), **bad)
    assert log == []


# ------------------------------------------------------------------ passar por vários pontos

@pytest.mark.parametrize("prof", NAMES)
def test_through_touches_every_point(prof):
    circle = [(500 + 100 * math.cos(a * math.tau / 24), 400 + 100 * math.sin(a * math.tau / 24)) for a in range(25)]
    for points in (MENU, circle, [(0, 0), (400, 0), (10, 5)]):
        for seed in range(25):
            pts = generate_path_through(points, prof, seed)
            assert (pts[0].x, pts[0].y) == points[0] and (pts[-1].x, pts[-1].y) == points[-1]
            assert all(b.t > a.t for a, b in zip(pts, pts[1:]))
            for x, y in points[1:-1]:
                assert min(math.hypot(q.x - x, q.y - y) for q in pts) < 1.5


def test_through_keeps_moving_and_slows_on_sharp_turns():
    p = PROFILES["robotic"]

    def corner_speed(points):
        pts = generate_path_through(points, p, 1)
        x, y = points[1]
        i = min(range(1, len(pts) - 1), key=lambda k: math.hypot(pts[k].x - x, pts[k].y - y))
        return min(speeds(pts)[i - 1:i + 1]) / max(speeds(pts))

    straight = corner_speed([(0, 0), (300, 0), (600, 0)])
    gentle = corner_speed([(0, 0), (300, 0), (560, 150)])
    right = corner_speed([(0, 0), (300, 0), (300, 300)])
    back = corner_speed([(0, 0), (300, 0), (0, 0)])
    assert straight > gentle > right > 0.15 > back


def test_extra_points_on_a_straight_line_do_not_change_the_pace():
    def mean(points):
        return sum(generate_path_through(points, "natural", s)[-1].t for s in range(150)) / 150
    assert mean([(0, 0), (200, 0), (400, 0), (800, 0)]) == pytest.approx(mean([(0, 0), (800, 0)]), rel=0.04)


def _off_the_lines(q, route):
    """Distância de ``q`` até a linha que liga os pontos (a última segue reto depois do fim)."""
    best = math.inf
    for i, ((ax, ay), (bx, by)) in enumerate(zip(route, route[1:])):
        dx, dy = bx - ax, by - ay
        k = max(0.0, ((q.x - ax) * dx + (q.y - ay) * dy) / (dx * dx + dy * dy))
        if i < len(route) - 2:
            k = min(1.0, k)
        best = min(best, math.hypot(q.x - ax - k * dx, q.y - ay - k * dy))
    return best


@pytest.mark.parametrize("prof", NAMES)
@pytest.mark.parametrize("width", [12, 24, 60])
def test_through_stays_inside_the_band(prof, width):
    # Num menu com itens de `width` px de altura, o cursor não pode escapar para o item vizinho.
    for route in (MENU, [(0, 0), (900, 0), (900, 700)], [(0, 0), (500, 30), (20, 60)]):
        for seed in range(25):
            pts = generate_path_through(route, prof, seed, target_width=width)
            assert max(_off_the_lines(q, route) for q in pts) < width / 2 + 1.5


def test_through_simple_cases():
    a, b = (10, 10), (400, 90)
    plain = generate_path(a, b, "natural", 5)
    assert generate_path_through([a, b], "natural", 5) == plain
    assert generate_path_through([a, a, b, b], "natural", 5) == plain     # repetidos não contam
    assert [q[:2] for q in generate_path_through([a, a, a], "natural", 5)] == [a]
    for bad in ([], [a], [a, (math.nan, 0), b]):
        with pytest.raises(ValueError):
            generate_path_through(bad)


def test_move_through_and_drawing():
    m, log = recorder()
    with m.hold():
        m.move_through(MENU)
    assert log[0] == ("down", "left") and log[-2:] == [("move", 520, 260), ("up", "left")]
    assert ("move", 300, 100) in log or any(abs(x - 300) <= 1 and abs(y - 100) <= 1 for _, x, y in log[1:-1])
    with pytest.raises(ValueError):
        m.move_through([])


# ------------------------------------------------------------------ rolagem

@pytest.mark.parametrize("prof", NAMES)
@pytest.mark.parametrize("amount", [120, -600, -1300, 50, -3000])
def test_scroll_adds_up(prof, amount):
    for seed in range(30):
        steps = generate_scroll(amount, prof, seed)
        assert sum(s.amount for s in steps) == amount
        assert all(s.amount * amount > 0 and abs(s.amount) <= 120 for s in steps)
        assert steps[0].t == 0 and all(b.t > a.t for a, b in zip(steps, steps[1:]))


def test_scroll_comes_in_bursts_with_pauses():
    gaps = [b.t - a.t for s in range(40) for st in [generate_scroll(-3600, "natural", s)] for a, b in zip(st, st[1:])]
    pauses = [g for g in gaps if g > 0.14]
    assert 0.08 < len(pauses) / len(gaps) < 0.35
    assert len({round(g, 5) for g in gaps}) > 200


def test_scroll_style_and_duration():
    def total(prof, **kw):
        return sum(generate_scroll(-2400, PROFILES[prof].with_(**kw), s)[-1].t for s in range(60)) / 60
    assert total("fast") < total("natural") < total("precise")
    assert total("natural", speed=2) == pytest.approx(total("natural") / 2)
    assert total("natural", duration=1.5) == pytest.approx(1.5)
    assert generate_scroll(0) == []
    assert [s.amount for s in generate_scroll(-250, PROFILES["natural"].with_(scroll_step=100), 1)] == [-100, -100, -50]
    for bad in [dict(scroll_step=0), dict(scroll_tick=-1), dict(scroll_jitter=1)]:
        with pytest.raises(ValueError):
            total("natural", **bad)
    with pytest.raises(ValueError):
        generate_scroll(math.inf)


def test_mouse_scroll():
    m, log = recorder()
    m.scroll(-300)
    assert log == [("scroll", 0, -120), ("scroll", 0, -120), ("scroll", 0, -60)]
    log.clear()
    m.scroll(120, horizontal=True)
    assert log == [("scroll", 120, 0)]
    with pytest.raises(NotImplementedError):
        Mouse(CallbackBackend(move=lambda x, y: None)).scroll(-120)


def test_actions_do_not_change_the_paths():
    quiet, busy = recorder()[0], recorder()[0]
    busy.scroll(-240)
    busy.double_click()
    assert quiet.path_to(500, 300) == busy.path_to(500, 300)


# ------------------------------------------------------------------ cliques e caixa

def test_double_and_triple_click():
    m, log = recorder()
    counts = []
    m.backend._press = lambda b: counts.append((b, m.click_count))
    m.double_click(50, 40)
    m.click(clicks=3, button="right")
    m.click()
    assert counts == [("left", 1), ("left", 2), ("right", 1), ("right", 2), ("right", 3), ("left", 1)]
    assert m.click_count == 1
    with pytest.raises(ValueError):
        m.click(clicks=0)


@pytest.mark.parametrize("prof", NAMES)
def test_double_click_is_quick_enough_for_the_system(prof):
    p = PROFILES[prof]
    assert p.click_hold_max + p.click_gap_max < 0.4  # o Windows aceita até 0,5 s entre os cliques


def test_hold_and_manual_press():
    m, log = recorder()
    m.press("right")
    m.release("right")
    assert log == [("down", "right"), ("up", "right")]
    with pytest.raises(RuntimeError):
        with m.hold():
            raise RuntimeError
    assert log[-2:] == [("down", "left"), ("up", "left")]


@pytest.mark.parametrize("box", [(100, 200, 120, 40), (0, 0, 1, 1), (-300, 50, 7, 3), (10.6, 20.4, 33.3, 12.5)])
def test_point_in_box_is_always_inside(box):
    left, top, w, h = box
    points = [point_in_box(*box, seed=s) for s in range(1500)]
    assert all(left <= x < left + w and top <= y < top + h for x, y in points)
    if w > 100:
        assert len({x for x, _ in points}) > 50
        assert abs(sum(x for x, _ in points) / len(points) - (left + w / 2)) < 2


def test_click_box():
    m, log = recorder(end_spread=1.0, speed=20)
    ends = set()
    for _ in range(30):
        log.clear()
        m.click_box(300, 200, 60, 24)
        (_, x, y), down, up = log[-3:]
        assert 300 <= x < 360 and 200 <= y < 224 and (down, up) == (("down", "left"), ("up", "left"))
        ends.add((x, y))
    assert len(ends) > 15
    m.click_box(300, 200, 60, 24, "right", clicks=2)
    assert log[-4:] == [("down", "right"), ("up", "right")] * 2
    for bad in [(0, 0, 0, 10), (0, 0, 10, -1), (0, math.nan, 10, 10)]:
        with pytest.raises(ValueError):
            m.click_box(*bad)


# ------------------------------------------------------------------ stop()

def stop_after(m, seconds):
    out = {}

    def run():
        time.sleep(seconds)
        out["at"], out["did"] = time.perf_counter(), m.stop()
    t = threading.Thread(target=run)
    t.start()
    return t, out


@pytest.mark.parametrize("action,button", [
    (lambda m: m.move_to(900, 500, duration=3), False),
    (lambda m: m.move_through(MENU, duration=3), False),
    (lambda m: m.move_by(900, 500, duration=3), False),
    (lambda m: m.click(900, 500, duration=3), False),
    (lambda m: m.drag_to(900, 500, duration=3), True),
    (lambda m: m.scroll(-6000, duration=3), False),
    (lambda m: m.click(click_hold_min=3, click_hold_max=3), True),
])
def test_stop_interrupts(action, button):
    m, log = recorder(speed=1)
    thread, out = stop_after(m, 0.12)
    with pytest.raises(MovementStopped):
        action(m)
    late = time.perf_counter() - out["at"]
    thread.join()
    assert out["did"] is True and late < 0.5
    pressed = [e for e in log if e[0] in ("down", "up")]
    assert pressed == ([("down", "left"), ("up", "left")] if button else [])  # nada clicado; nada preso
    log.clear()
    m.move_to(50, 50, speed=6)          # o próximo movimento funciona normalmente
    assert log[-1] == ("move", 50, 50)


def test_stop_without_anything_running_does_nothing():
    m, log = recorder()
    assert m.stop() is False
    m.move_to(80, 80)
    assert log[-1] == ("move", 80, 80)


# ------------------------------------------------------------------ backends (sempre falsos)

@pytest.mark.skipif(sys.platform != "win32", reason="só Windows")
def test_win32_wheel():
    from mousenoise import Win32Backend
    calls = []
    b = Win32Backend()
    b._u = types.SimpleNamespace(mouse_event=lambda *a: calls.append(a))
    b.scroll(0, -120)
    b.scroll(60, 0)
    assert calls == [(0x0800, 0, 0, -120, 0), (0x1000, 0, 0, 60, 0)]


def test_pynput_scrolls_whole_notches_and_groups_clicks(monkeypatch):
    calls = []

    class Controller:
        position = (0, 0)

        def __enter__(self):
            calls.append("group")

        def __exit__(self, *a):
            calls.append("end")

        def __getattr__(self, name):
            return lambda *a: calls.append((name, *a))

    mouse = types.ModuleType("pynput.mouse")
    mouse.Controller, mouse.Button = Controller, types.SimpleNamespace(left="L", right="R", middle="M")
    package = types.ModuleType("pynput")
    package.mouse = mouse
    monkeypatch.setitem(sys.modules, "pynput", package)
    monkeypatch.setitem(sys.modules, "pynput.mouse", mouse)
    from mousenoise import PynputBackend
    m = Mouse(PynputBackend(), profile="fast", speed=6)
    m.scroll(-300)
    m.scroll(-60)                       # 60 que sobraram + 60 = mais um clique da rodinha
    assert calls == [("scroll", 0, -1)] * 3
    assert all(type(v) is int for c in calls for v in c[1:])
    calls.clear()
    m.double_click()
    assert calls == ["group", ("press", "L"), ("release", "L"), ("press", "L"), ("release", "L"), "end"]


@pytest.mark.parametrize("platform,sent", [("win32", [-120, -60]), ("linux", [-1])])
def test_pyautogui_scroll_units(monkeypatch, platform, sent):
    calls = []
    fake = types.ModuleType("pyautogui")
    fake.vscroll = lambda n, _pause: calls.append(n)
    fake.hscroll = lambda n, _pause: calls.append(("h", n))
    monkeypatch.setitem(sys.modules, "pyautogui", fake)
    monkeypatch.setattr("mousenoise.mouse.sys", types.SimpleNamespace(platform=platform))
    from mousenoise import PyAutoGUIBackend
    b = PyAutoGUIBackend()
    b.scroll(0, -120)
    b.scroll(0, -60)
    assert calls == sent
    if platform == "win32":
        with pytest.raises(NotImplementedError):
            b.scroll(120, 0)
    else:
        b.scroll(120, 0)
        assert calls[-1] == ("h", 1)
