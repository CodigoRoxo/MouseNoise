"""AsyncMouse, pontes de navegador e pré-visualização. Nunca toca no mouse de verdade."""

import asyncio
import pathlib
import sys
import threading
import time
import types

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "python"))

from mousenoise import (AsyncMouse, CallbackBackend, Mouse, MovementStopped, async_playwright_mouse,  # noqa: E402
                        playwright_mouse)
from mousenoise.__main__ import main  # noqa: E402


def async_recorder(**kw):
    log = []

    def write(name):
        async def call(*args):
            await asyncio.sleep(0)
            log.append((name, *args))
        return call
    backend = CallbackBackend(move=write("move"), press=write("down"), release=write("up"), scroll=write("scroll"))
    return AsyncMouse(backend, profile="fast", seed=1, **kw), log


def test_async_actions():
    async def run():
        m, log = async_recorder(speed=6)
        await m.click(120, 80, button="right")
        assert log[-3:] == [("move", 120, 80), ("down", "right"), ("up", "right")]
        log.clear()
        await m.double_click()
        await m.scroll(-240)
        assert log == [("down", "left"), ("up", "left")] * 2 + [("scroll", 0, -120)] * 2
        log.clear()
        async with m.hold():
            await m.move_through([(200, 80), (200, 160)])
        assert log[0] == ("down", "left") and log[-2:] == [("move", 200, 160), ("up", "left")]
        with m.using("precise"):
            assert m.path_to(500, 500)[0][:2] == (200, 160)
        m.profile = "lazy"
        await m.click_box({"x": 10, "y": 20, "width": 30, "height": 12})
        assert 10 <= log[-3][1] < 40 and 20 <= log[-3][2] < 32
    asyncio.run(run())


def test_async_does_not_block_the_program():
    async def run():
        m, _ = async_recorder()
        ticks = 0
        task = asyncio.ensure_future(m.move_to(900, 500, duration=0.5))
        while not task.done():
            await asyncio.sleep(0.01)
            ticks += 1
        await task
        assert ticks > 8
    asyncio.run(run())


def test_async_actions_take_turns():
    async def run():
        m, log = async_recorder(speed=8)
        await asyncio.gather(m.click(300, 0), m.click(0, 300))
        assert [e for e in log if e[0] != "move"] == [("down", "left"), ("up", "left")] * 2
        first = log.index(("down", "left"))
        assert log[first - 1] == ("move", 300, 0) and log[-3] == ("move", 0, 300)
    asyncio.run(run())


def test_cancelling_releases_the_button():
    async def run():
        m, log = async_recorder()
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(m.drag_to(900, 500, duration=5), 0.3)
        assert log[0] == ("down", "left") and log[-1] == ("up", "left")
        size = len(log)
        await asyncio.sleep(0.1)
        assert len(log) == size                 # nada continua mexendo por trás
        await m.move_to(10, 10, duration=0.1)   # e o mouse segue utilizável
        assert log[-1] == ("move", 10, 10)
    start = time.perf_counter()
    asyncio.run(run())
    assert time.perf_counter() - start < 3


def test_async_stop_and_errors():
    async def run():
        m, log = async_recorder()
        assert m.stop() is False
        task = asyncio.ensure_future(m.click(900, 500, duration=5))
        await asyncio.sleep(0.2)
        assert m.stop() is True
        with pytest.raises(MovementStopped):
            await task
        assert ("down", "left") not in log
        with pytest.raises(ValueError):
            await m.move_to(1, 1, speed=-1)
    asyncio.run(run())


def test_async_mouse_works_in_a_second_loop():
    m, log = async_recorder(speed=8)
    for x in (50, 90):
        asyncio.run(m.move_to(x, 5))
        assert log[-1] == ("move", x, 5)


def test_click_box_accepts_the_whole_box():
    log = []
    m = Mouse(CallbackBackend(move=lambda x, y: log.append((x, y))), profile="fast", speed=8)
    for box in [(100, 50, 40, 20), {"x": 100, "y": 50, "width": 40, "height": 20}]:
        m.click_box(box, button="right")
        assert 100 <= log[-1][0] < 140 and 50 <= log[-1][1] < 70
    with pytest.raises(ValueError, match="visível"):
        m.click_box(None)


def test_playwright_bridges_refuse_the_wrong_api():
    async def move(x, y):
        pass
    asynchronous = types.SimpleNamespace(mouse=types.SimpleNamespace(move=move))
    synchronous = types.SimpleNamespace(mouse=types.SimpleNamespace(move=lambda x, y: None))
    assert isinstance(playwright_mouse(synchronous), Mouse)
    assert isinstance(async_playwright_mouse(asynchronous), AsyncMouse)
    with pytest.raises(TypeError):
        playwright_mouse(asynchronous)
    with pytest.raises(TypeError):
        async_playwright_mouse(synchronous)


def test_selenium_bridge():
    pytest.importorskip("selenium")
    from mousenoise import selenium_mouse

    sent = []

    class Driver:
        def execute_script(self, *_):
            return [200, 100]

        def execute(self, _, params):
            sent.append([a for d in params["actions"] for a in d["actions"]])

    m = selenium_mouse(Driver(), profile="fast", seed=1, speed=6)
    m.move_to(500, -40)                                    # fora da janela: para na borda
    assert (sent[-1][0]["x"], sent[-1][0]["y"]) == (199, 0) and sent[-1][0]["duration"] == 0
    sent.clear()
    m.double_click()
    assert [a["type"] for a in sent[0]] == ["pause", "pointerDown", "pause", "pointerUp"] * 2 and len(sent) == 1
    sent.clear()
    threading.Timer(0.1, m.stop).start()
    with pytest.raises(MovementStopped):
        m.click(click_hold_min=2, click_hold_max=2)
    assert sent == []
    m.scroll(-120)
    assert [(a["type"], a["deltaY"]) for a in sent[0]] == [("scroll", 120)]
    with pytest.raises(ValueError):
        m.click(button="esquerdo")


def test_preview_command(tmp_path, capsys):
    out = tmp_path / "a.svg"
    assert main(["-o", str(out), "-n", "3", "-d", "0.4", "--set", "tremor_px=0"]) == 0
    svg = out.read_text(encoding="utf-8")
    assert svg.count("<polyline") == 3 and "0.40 a 0.40 s" in capsys.readouterr().out
    assert main(["0,0", "300,0", "300,200", "-o", str(out), "-w", "24"]) == 0
    assert out.read_text(encoding="utf-8").count('r="7"') == 3
    for bad in (["10"], ["1,2"], ["--set", "tremr=1"], ["--set", "x"], ["-s", "0"], ["-s", "1", "-d", "1"], ["-n", "0"]):
        with pytest.raises(SystemExit):
            main(["-o", str(tmp_path / "b.svg"), *bad])
    assert not (tmp_path / "b.svg").exists()
