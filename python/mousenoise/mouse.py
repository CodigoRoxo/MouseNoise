"""Execução da trajetória num mouse real (ou em qualquer callback)."""

from __future__ import annotations

import sys
import time
from typing import Callable, Optional, Protocol, Sequence

from .path import Point, Tracker, generate_path, lround, to_deltas
from .profile import Profile, get_profile


class Backend(Protocol):
    def position(self) -> tuple[int, int]: ...
    def move(self, x: int, y: int) -> None: ...
    def move_relative(self, dx: int, dy: int) -> None: ...
    def press(self, button: str) -> None: ...
    def release(self, button: str) -> None: ...


class Win32Backend:
    """Windows nativo via ctypes — zero dependências."""

    _FLAGS = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040)}

    def __init__(self):
        import ctypes
        from ctypes import wintypes

        self._u = ctypes.windll.user32
        try:
            self._u.SetProcessDPIAware()
        except Exception:
            pass
        self._u.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        self._u.GetCursorPos.restype = wintypes.BOOL
        self._u.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
        self._u.SetCursorPos.restype = wintypes.BOOL
        self._u.mouse_event.argtypes = [
            wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t
        ]
        self._u.mouse_event.restype = None
        self._wintypes = wintypes
        self._ct = ctypes

    def position(self):
        pt = self._wintypes.POINT()
        self._u.GetCursorPos(self._ct.byref(pt))
        return pt.x, pt.y

    def move(self, x, y):
        self._u.SetCursorPos(int(x), int(y))

    def move_relative(self, dx, dy):
        self._u.mouse_event(0x0001, int(dx), int(dy), 0, 0)  # MOUSEEVENTF_MOVE

    def _button(self, button, i):
        if button not in self._FLAGS:
            raise ValueError(f"Botão desconhecido {button!r}. Opções: {sorted(self._FLAGS)}")
        self._u.mouse_event(self._FLAGS[button][i], 0, 0, 0, 0)

    def press(self, button="left"):
        self._button(button, 0)

    def release(self, button="left"):
        self._button(button, 1)


class PynputBackend:
    def __init__(self):
        from pynput.mouse import Button, Controller

        self._m, self._b = Controller(), Button

    def position(self):
        x, y = self._m.position
        return int(x), int(y)

    def move(self, x, y):
        self._m.position = (x, y)

    def move_relative(self, dx, dy):
        self._m.move(dx, dy)

    def press(self, button="left"):
        self._m.press(getattr(self._b, button))

    def release(self, button="left"):
        self._m.release(getattr(self._b, button))


class PyAutoGUIBackend:
    def __init__(self):
        import pyautogui

        pyautogui.PAUSE = 0
        pyautogui.MINIMUM_DURATION = 0
        self._g = pyautogui

    def position(self):
        x, y = self._g.position()
        return int(x), int(y)

    def move(self, x, y):
        self._g.moveTo(x, y, _pause=False)

    def move_relative(self, dx, dy):
        self._g.moveRel(dx, dy, _pause=False)

    def press(self, button="left"):
        self._g.mouseDown(button=button, _pause=False)

    def release(self, button="left"):
        self._g.mouseUp(button=button, _pause=False)


class CallbackBackend:
    """Para engines, jogos, Selenium, Playwright, testes... qualquer coisa."""

    def __init__(self, move: Callable[[int, int], None],
                 position: Optional[Callable[[], tuple[int, int]]] = None,
                 press: Optional[Callable[[str], None]] = None,
                 release: Optional[Callable[[str], None]] = None,
                 move_relative: Optional[Callable[[int, int], None]] = None):
        self._move = move
        self._pos = position
        self._press = press
        self._release = release
        self._move_rel = move_relative
        self._last = (0, 0)

    def position(self):
        return self._pos() if self._pos else self._last

    def move(self, x, y):
        self._last = (x, y)
        self._move(x, y)

    def move_relative(self, dx, dy):
        if self._move_rel is None:
            raise NotImplementedError("passe move_relative= para usar o modo relativo")
        self._last = (self._last[0] + dx, self._last[1] + dy)
        self._move_rel(dx, dy)

    def press(self, button="left"):
        if self._press:
            self._press(button)

    def release(self, button="left"):
        if self._release:
            self._release(button)


def default_backend() -> Backend:
    if sys.platform == "win32":
        return Win32Backend()
    for cls in (PynputBackend, PyAutoGUIBackend):
        try:
            return cls()
        except Exception:  # não instalado, ou instalado mas sem tela (ex.: Linux sem DISPLAY)
            continue
    raise RuntimeError("Nenhum backend disponível: instale 'pynput' ou 'pyautogui', "
                       "ou passe um CallbackBackend.")


# Antes do Python 3.11, time.sleep() no Windows só acorda a cada ~15,6 ms: os pontos
# (8 ms) sairiam em rajadas. Nesse caso, o trecho final da espera é ativo.
_COARSE_SLEEP = 0.016 if sys.platform == "win32" and sys.version_info < (3, 11) else 0.0


def _sleep_until(due: float) -> None:
    delay = due - time.perf_counter()
    if delay > _COARSE_SLEEP:
        time.sleep(delay - _COARSE_SLEEP)
    while time.perf_counter() < due:
        time.sleep(0)


def play(path: Sequence[Point], backend: Backend) -> None:
    """Reproduz a trajetória respeitando os tempos de cada ponto."""
    t0 = time.perf_counter()
    last = None
    for p in path:
        _sleep_until(t0 + p.t)
        xy = (lround(p.x), lround(p.y))
        if xy != last:
            backend.move(*xy)
            last = xy


def play_relative(path: Sequence[Point], backend: Backend) -> None:
    """Reproduz a trajetória enviando deslocamentos relativos (raw input)."""
    t0 = time.perf_counter()
    for dx, dy, t in to_deltas(path):
        _sleep_until(t0 + t)
        backend.move_relative(dx, dy)


class Mouse:
    """API de alto nível.

    >>> m = Mouse(profile="natural")
    >>> m.move_to(800, 400)
    >>> m.drag_to(1200, 420)
    """

    def __init__(self, backend: Optional[Backend] = None,
                 profile: "Profile | str | None" = None, seed: Optional[int] = None,
                 relative: bool = False):
        """``relative=True`` envia deslocamentos (mouse_event/SendInput relativo)
        em vez de posicionar o cursor — necessário em jogos com raw input,
        RDP e VMs, onde ``SetCursorPos`` é ignorado."""
        if isinstance(backend, (str, Profile)):
            raise TypeError("o 1º argumento é o backend; para o perfil use Mouse(profile=...)")
        get_profile(profile)  # nome de perfil errado falha aqui, não no 1º movimento
        self.backend = backend or default_backend()
        self.relative = relative
        self.profile = profile
        self._seed = seed

    def _next_seed(self) -> Optional[int]:
        if self._seed is None:
            return None
        s = self._seed
        self._seed = (self._seed + 1) & 0xFFFFFFFFFFFFFFFF
        return s

    def _eff_speed(self, speed: Optional[float]) -> Optional[float]:
        if speed is None:
            return None
        return get_profile(self.profile).speed * float(speed)

    def path_to(self, x: float, y: float, target_width: Optional[float] = None,
                speed: Optional[float] = None) -> list[Point]:
        return generate_path(self.backend.position(), (x, y), self.profile, self._next_seed(),
                             target_width=target_width, speed=self._eff_speed(speed))

    def _run(self, path: Sequence[Point]) -> None:
        (play_relative if self.relative else play)(path, self.backend)

    def move_to(self, x: float, y: float, target_width: Optional[float] = None,
                speed: Optional[float] = None) -> None:
        """Move até (x, y). ``target_width`` = tamanho do elemento em px."""
        self._run(self.path_to(x, y, target_width, speed))

    def move_by(self, dx: float, dy: float, target_width: Optional[float] = None,
                speed: Optional[float] = None) -> None:
        """Movimento relativo de (dx, dy) — ex.: alvo achado a partir do centro do FOV."""
        path = generate_path((0, 0), (dx, dy), self.profile, self._next_seed(),
                             target_width=target_width, speed=self._eff_speed(speed))
        if self.relative:
            play_relative(path, self.backend)
        else:
            ox, oy = self.backend.position()
            play([Point(p.x + ox, p.y + oy, p.t) for p in path], self.backend)

    def drag_to(self, x: float, y: float, button: str = "left", **kw) -> None:
        """Arrasta da posição atual até (x, y) com ``button`` pressionado."""
        path = self.path_to(x, y, **kw)  # parâmetro inválido falha antes de apertar o botão
        try:
            self.backend.press(button)
            time.sleep(0.06)
            self._run(path)
            time.sleep(0.05)
        finally:
            self.backend.release(button)

    def click(self, x: Optional[float] = None, y: Optional[float] = None, button: str = "left",
              **kw) -> None:
        """Move até (x, y) e clica. Sem coordenadas, clica onde o cursor já está."""
        if (x is None) != (y is None):
            raise ValueError("passe x e y juntos, ou nenhum dos dois para clicar no lugar")
        if x is not None:
            self.move_to(x, y, **kw)
        try:
            self.backend.press(button)
            time.sleep(0.07)
        finally:
            self.backend.release(button)

    def tracker(self, start: Optional[Sequence[float]] = None,
                target_width: Optional[float] = None,
                speed: Optional[float] = None,
                lead: float = 1.0) -> Tracker:
        """Cria um :class:`Tracker` para perseguir um alvo em movimento."""
        pos = (0.0, 0.0) if (start is None and self.relative) else (start or self.backend.position())
        return Tracker(pos, self.profile, self._next_seed(),
                       target_width=target_width, speed=self._eff_speed(speed), lead=lead)

    def follow(self, target_fn: Callable[[], Optional[Sequence[float]]],
               target_width: Optional[float] = None,
               speed: Optional[float] = None,
               lead: float = 1.0) -> None:
        """Segue um alvo móvel em tempo real enquanto ``target_fn()`` retornar ``(x, y)``.

        Quando ``target_fn()`` retornar ``None`` (ex.: botão solto), o loop encerra.
        Preserva velocidade e projeta o ponto futuro do alvo a cada passo.
        """
        tr = self.tracker(self.backend.position(), target_width=target_width, speed=speed, lead=lead)
        dt_nom = 1.0 / tr.profile.sample_rate
        t_prev = time.perf_counter()
        last_xy = None
        while True:
            target = target_fn()
            if target is None:
                break
            now = time.perf_counter()
            dt = max(1e-4, now - t_prev)
            t_prev = now
            if self.relative:
                dx, dy, _ = tr.step_delta(target, dt)
                if dx != 0 or dy != 0:
                    self.backend.move_relative(dx, dy)
            else:
                pt = tr.step(target, dt)
                xy = (lround(pt.x), lround(pt.y))
                if xy != last_xy:
                    self.backend.move(*xy)
                    last_xy = xy
            sleep_for = dt_nom - (time.perf_counter() - now)
            if sleep_for > 0:
                time.sleep(sleep_for)

    def follow_by(self, offset_fn: Callable[[], Optional[Sequence[float]]],
                  target_width: Optional[float] = None,
                  speed: Optional[float] = None,
                  lead: float = 1.0) -> None:
        """Segue um alvo móvel cujo deslocamento ``(ox, oy)`` é relativo ao cursor.

        Desacopla o movimento do próprio cursor da velocidade estimada do alvo no mundo.
        Encerra quando ``offset_fn()`` retornar ``None``.
        """
        tr = self.tracker((0.0, 0.0), target_width=target_width, speed=speed, lead=lead)
        dt_nom = 1.0 / tr.profile.sample_rate
        t_prev = time.perf_counter()
        ox0, oy0 = (0, 0) if self.relative else self.backend.position()
        last_xy = None
        while True:
            offset = offset_fn()
            if offset is None:
                break
            now = time.perf_counter()
            dt = max(1e-4, now - t_prev)
            t_prev = now
            if self.relative:
                dx, dy, _ = tr.step_by(offset, dt)
                if dx != 0 or dy != 0:
                    self.backend.move_relative(dx, dy)
            else:
                pt = tr.step((tr.x + float(offset[0]), tr.y + float(offset[1])), dt)
                xy = (lround(ox0 + pt.x), lround(oy0 + pt.y))
                if xy != last_xy:
                    self.backend.move(*xy)
                    last_xy = xy
            sleep_for = dt_nom - (time.perf_counter() - now)
            if sleep_for > 0:
                time.sleep(sleep_for)
