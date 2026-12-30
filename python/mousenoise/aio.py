"""Versão ``async`` do :class:`Mouse`, para asyncio e para o Playwright assíncrono."""

from __future__ import annotations

import asyncio
import inspect
from contextlib import contextmanager
from functools import partial, wraps
from typing import Optional

from .mouse import Mouse, PyAutoGUIBackend, PynputBackend, Win32Backend


class _LoopBackend:
    """Chama as funções do backend dentro do event loop, esperando as que forem ``async``."""

    def __init__(self, inner):
        self._inner = inner
        self.loop: Optional[asyncio.AbstractEventLoop] = None

    def _call(self, name, *args):
        async def call():
            result = getattr(self._inner, name)(*args)
            if inspect.isawaitable(result):
                await result
        asyncio.run_coroutine_threadsafe(call(), self.loop).result()

    def position(self):
        return self._inner.position()

    def move(self, x, y):
        self._call("move", x, y)

    def move_relative(self, dx, dy):
        self._call("move_relative", dx, dy)

    def press(self, button="left"):
        self._call("press", button)

    def release(self, button="left"):
        self._call("release", button)

    def scroll(self, dx, dy):
        self._call("scroll", dx, dy)


def _async(name):
    method = getattr(Mouse, name)

    @wraps(method)
    async def call(self, *args, **kw):
        return await self._run(partial(method, self.mouse, *args, **kw))
    return call


class AsyncMouse:
    """O mesmo que :class:`Mouse`, com ``await``: o programa continua rodando durante o movimento.

    >>> mouse = AsyncMouse(profile="natural")
    >>> await mouse.click(300, 300)
    >>> async with mouse.hold():
    ...     await mouse.move_through([(300, 200), (420, 260)])

    As funções de um ``CallbackBackend`` podem ser ``async``, menos ``position``. Duas ações no
    mesmo mouse esperam a vez. Cancelar a tarefa interrompe o movimento e solta o botão.
    """

    def __init__(self, backend=None, profile=None, seed: Optional[int] = None, relative: bool = False,
                 **changes):
        self.mouse = Mouse(backend, profile, seed, relative, **changes)
        self._wrapped = None
        if not isinstance(self.mouse.backend, (Win32Backend, PynputBackend, PyAutoGUIBackend)):
            self._wrapped = self.mouse.backend = _LoopBackend(self.mouse.backend)
        self._lock: Optional[asyncio.Lock] = None
        self._loop = None

    async def _run(self, action):
        loop = asyncio.get_running_loop()
        if self._loop is not loop:
            self._loop, self._lock = loop, asyncio.Lock()
            if self._wrapped:
                self._wrapped.loop = loop
        async with self._lock:
            job = loop.run_in_executor(None, action)
            try:
                return await asyncio.shield(job)
            except asyncio.CancelledError:
                while not job.done():  # espera soltar o botão antes de devolver o controle
                    self.mouse.stop()
                    await asyncio.wait([job], timeout=0.02)
                if not job.cancelled():
                    job.exception()
                raise

    move_to = _async("move_to")
    move_by = _async("move_by")
    move_through = _async("move_through")
    drag_to = _async("drag_to")
    click = _async("click")
    double_click = _async("double_click")
    click_box = _async("click_box")
    scroll = _async("scroll")
    press = _async("press")
    release = _async("release")

    def hold(self, button: str = "left") -> "_Hold":
        """Botão apertado só dentro do ``async with``."""
        return _Hold(self, button)

    @contextmanager
    def using(self, profile=None, **changes):
        """Estilo temporário, com ``with`` comum. Ver :meth:`Mouse.using`."""
        with self.mouse.using(profile, **changes):
            yield self

    @property
    def profile(self):
        return self.mouse.profile

    @profile.setter
    def profile(self, value):
        self.mouse.profile = value

    @property
    def click_count(self) -> int:
        return self.mouse.click_count

    def path_to(self, *args, **kw):
        """Só devolve os pontos, sem mover. Não precisa de ``await``."""
        return self.mouse.path_to(*args, **kw)

    def stop(self) -> bool:
        """Interrompe a ação em andamento. Não precisa de ``await``."""
        return self.mouse.stop()


class _Hold:
    def __init__(self, mouse: AsyncMouse, button: str):
        self._mouse, self._button = mouse, button

    async def __aenter__(self):
        try:
            await self._mouse.press(self._button)
        except BaseException:
            await self._mouse.release(self._button)
            raise
        return self._mouse

    async def __aexit__(self, *exc):
        await self._mouse.release(self._button)
