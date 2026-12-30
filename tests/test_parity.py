"""Garante que Python e C++ geram a MESMA trajetória para a mesma seed.

Requer o binário cpp/build/dump_path(.exe); o teste é pulado se não existir.
"""

import os
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from mousenoise import generate_path  # noqa: E402

# build.ps1/Makefile geram em build/; o CMake com Visual Studio, em build/Release/.
EXE = max((p for d in ["cpp/build", "cpp/build/Release"] for n in ["dump_path.exe", "dump_path"]
           for p in [ROOT / d / n] if p.is_file()), key=lambda p: p.stat().st_mtime, default=None)


def test_cpp_binary_exists_on_ci():
    # Sem isto, um build quebrado faria a paridade ser pulada em silêncio no CI.
    assert EXE is not None or not os.environ.get("CI")

CASES = [
    (prof, seed, s, e)
    for prof in ["natural", "precise", "fast", "lazy", "robotic"]
    for seed in [1, 42, 123456789, 18446744073709551615]
    for s, e in [((100, 300), (900, 250)), ((50, 50), (60, 40)), ((1200, 800), (300, 100))]
]


@pytest.mark.skipif(EXE is None, reason="compile cpp/tools/dump_path.cpp primeiro")
@pytest.mark.parametrize("prof,seed,start,end", CASES)
def test_python_matches_cpp(prof, seed, start, end):
    out = subprocess.run([str(EXE), prof, str(seed), *map(str, (*start, *end))],
                         capture_output=True, text=True, check=True).stdout
    cpp = [tuple(map(float, line.split(","))) for line in out.split()]
    py = generate_path(start, end, prof, seed)
    assert len(cpp) == len(py)
    for (cx, cy, ct), p in zip(cpp, py):
        assert abs(cx - p.x) < 1e-6 and abs(cy - p.y) < 1e-6 and abs(ct - p.t) < 1e-9


@pytest.mark.skipif(EXE is None, reason="compile cpp/tools/dump_path.cpp primeiro")
@pytest.mark.parametrize("seed", range(20))
def test_end_spread_matches_cpp(seed):
    from mousenoise import PROFILES
    py = generate_path((0, 0), (640, -210), PROFILES["natural"].with_(end_spread=1.0), seed)
    cpp = _cpp("spread", seed, 0, 0, 640, -210)
    assert len(cpp) == len(py)
    for (cx, cy, ct), p in zip(cpp, py):
        assert abs(cx - p.x) < 1e-6 and abs(cy - p.y) < 1e-6 and abs(ct - p.t) < 1e-9


TUNED = [(prof, seed, w, sp) for prof in ["natural", "fast", "lazy"]
         for seed in [3, 99] for w, sp in [(5, 1.0), (80, 2.5), (20, 0.5)]]


def _cpp(*args):
    out = subprocess.run([str(EXE), *map(str, args)], capture_output=True, text=True, check=True).stdout
    return [tuple(map(float, line.split(","))) for line in out.split()]


@pytest.mark.skipif(EXE is None, reason="compile cpp/tools/dump_path.cpp primeiro")
@pytest.mark.parametrize("prof,seed,width,speed", TUNED)
def test_speed_width_and_deltas_match_cpp(prof, seed, width, speed):
    from mousenoise import to_deltas
    py = generate_path((-37.5, 12.5), (845.5, -300.5), prof, seed, target_width=width, speed=speed)
    cpp = _cpp(prof, seed, -37.5, 12.5, 845.5, -300.5, width, speed)
    assert len(cpp) == len(py)
    for (cx, cy, ct), p in zip(cpp, py):
        assert abs(cx - p.x) < 1e-6 and abs(cy - p.y) < 1e-6 and abs(ct - p.t) < 1e-9
    d_cpp = _cpp(prof, seed, -37.5, 12.5, 845.5, -300.5, width, speed, "d")
    d_py = to_deltas(py)
    assert [(int(a), int(b)) for a, b, _ in d_cpp] == [(a, b) for a, b, _ in d_py]


@pytest.mark.skipif(EXE is None, reason="compile cpp/tools/dump_path.cpp primeiro")
@pytest.mark.parametrize("prof,seed,width,speed", TUNED)
def test_tracker_matches_cpp(prof, seed, width, speed):
    from mousenoise import Tracker
    tr = Tracker((-37.5, 12.5), prof, seed, target_width=width, speed=speed)
    dt = 1.0 / tr.profile.sample_rate
    gx, gy = 845.5, -300.5
    py_pts = []
    for step in range(1, 141):
        if 25 <= step < 100:
            gx += 400.0 * dt
            gy += 250.0 * dt
        drift = (0.0, 120.0) if step >= 50 else (0.0, 0.0)
        py_pts.append(tr.step((gx, gy), dt, drift=drift))
    cpp_pts = _cpp(prof, seed, -37.5, 12.5, 845.5, -300.5, width, speed, "t")
    assert len(cpp_pts) == len(py_pts)
    for (cx, cy, ct), p in zip(cpp_pts, py_pts):
        assert abs(cx - p.x) < 1e-6 and abs(cy - p.y) < 1e-6 and abs(ct - p.t) < 1e-9

    tr_d = Tracker((-37.5, 12.5), prof, seed, target_width=width, speed=speed)
    gx, gy = 845.5, -300.5
    py_deltas = []
    for step in range(1, 141):
        if 25 <= step < 100:
            gx += 400.0 * dt
            gy += 250.0 * dt
        drift = (0.0, 120.0) if step >= 50 else (0.0, 0.0)
        py_deltas.append(tr_d.step_delta((gx, gy), dt, drift=drift))
    cpp_deltas = _cpp(prof, seed, -37.5, 12.5, 845.5, -300.5, width, speed, "td")
    assert [(int(a), int(b)) for a, b, _ in cpp_deltas] == [(a, b) for a, b, _ in py_deltas]


ROUTES = [
    [(100, 100), (300, 100), (300, 260), (520, 260)],
    [(0, 0), (400, 0), (10, 5)],
    [(5, 5), (5.2, 5.1), (300, 40), (300.1, 40.2)],
    [(900 - 37.5 * i, 300 + (i % 3) * 21.25) for i in range(20)],
    [(3 * i, i * i / 40) for i in range(120)],
]


@pytest.mark.skipif(EXE is None, reason="compile cpp/tools/dump_path.cpp primeiro")
@pytest.mark.parametrize("prof", ["natural", "precise", "fast", "lazy", "robotic", "spread"])
@pytest.mark.parametrize("route", range(len(ROUTES)))
@pytest.mark.parametrize("seed,width,speed,duration", [(1, 20, 1, 0), (7, 6, 2.5, 0), (42, 60, 0.6, 0), (9, 24, 1, 0.45)])
def test_through_and_duration_match_cpp(prof, route, seed, width, speed, duration):
    from mousenoise import PROFILES, generate_path_through
    p = PROFILES["natural"].with_(end_spread=1.0) if prof == "spread" else PROFILES[prof]
    p = p.with_(target_width=width, speed=speed, duration=duration)
    points = ROUTES[route]
    py = generate_path_through(points, p, seed)
    cpp = _cpp("through", prof, seed, width, speed, duration, *[repr(float(v)) for q in points for v in q])
    assert len(cpp) == len(py)
    for (cx, cy, ct), q in zip(cpp, py):
        assert abs(cx - q.x) < 1e-6 and abs(cy - q.y) < 1e-6 and abs(ct - q.t) < 1e-9


@pytest.mark.skipif(EXE is None, reason="compile cpp/tools/dump_path.cpp primeiro")
@pytest.mark.parametrize("prof", ["natural", "precise", "fast", "lazy", "robotic"])
@pytest.mark.parametrize("seed,amount,speed,duration", [(1, -600, 1, 0), (2, 3000, 2, 0), (3, -1250, 1, 1.5), (4, 0, 1, 0)])
def test_scroll_matches_cpp(prof, seed, amount, speed, duration):
    from mousenoise import PROFILES, generate_scroll
    py = generate_scroll(amount, PROFILES[prof].with_(speed=speed, duration=duration), seed)
    cpp = _cpp("scroll", prof, seed, amount, speed, duration)
    assert [int(a) for a, _ in cpp] == [s.amount for s in py]
    assert all(abs(t - s.t) < 1e-9 for (_, t), s in zip(cpp, py))


@pytest.mark.skipif(EXE is None, reason="compile cpp/tools/dump_path.cpp primeiro")
@pytest.mark.parametrize("box", [(100, 200, 120, 40), (-300, 50, 7, 3), (10.6, 20.4, 33.3, 12.5)])
def test_point_in_box_matches_cpp(box):
    from mousenoise import point_in_box
    for seed in range(12):
        assert _cpp("box", seed, *box) == [point_in_box(*box, seed=seed)]
