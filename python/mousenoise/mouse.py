"""Execução da trajetória num mouse real (ou em qualquer callback)."""

from __future__ import annotations

import os
import sys
import threading
import time
from contextlib import contextmanager, nullcontext
from typing import Callable, Iterable, Iterator, Mapping, Optional, Protocol, Sequence

from .noise import Rng
from .path import (Point, Tracker, _validate_profile, generate_path, generate_path_through, generate_scroll,
                   lround, point_in_box, to_deltas)
from .profile import Profile, get_profile


class MovementStopped(Exception):
    """A ação em andamento foi interrompida por :meth:`Mouse.stop`."""


class Backend(Protocol):
    def position(self) -> tuple[int, int]: ...
    def move(self, x: int, y: int) -> None: ...
    def move_relative(self, dx: int, dy: int) -> None: ...
    def press(self, button: str) -> None: ...
    def release(self, button: str) -> None: ...
    # dx > 0 = direita, dy > 0 = para cima; 120 = um "clique" da rodinha. Só para Mouse.scroll.
    def scroll(self, dx: int, dy: int) -> None: ...


class _Notches:
    """Junta frações até dar um "clique" inteiro, para APIs que só rolam de clique em clique."""

    def __init__(self):
        self._left = [0, 0]

    def __call__(self, *amounts):
        out = []
        for i, amount in enumerate(amounts):
            total = self._left[i] + amount
            whole = int(total / 120)
            self._left[i] = total - whole * 120
            out.append(whole)
        return out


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

    def scroll(self, dx, dy):
        if dy:
            self._u.mouse_event(0x0800, 0, 0, int(dy), 0)  # MOUSEEVENTF_WHEEL
        if dx:
            self._u.mouse_event(0x1000, 0, 0, int(dx), 0)  # MOUSEEVENTF_HWHEEL


class PynputBackend:
    def __init__(self):
        from pynput.mouse import Button, Controller

        self._m, self._b = Controller(), Button
        self._notches = _Notches()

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

    def click_group(self):
        """O macOS só reconhece um clique duplo se os cliques vierem no mesmo grupo."""
        return self._m

    def scroll(self, dx, dy):
        dx, dy = self._notches(dx, dy)
        if dx or dy:
            self._m.scroll(dx, dy)


class PyAutoGUIBackend:
    def __init__(self):
        import pyautogui

        pyautogui.PAUSE = 0
        pyautogui.MINIMUM_DURATION = 0
        self._g = pyautogui
        self._notches = _Notches()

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

    def scroll(self, dx, dy):
        if sys.platform == "win32":
            if dx:
                raise NotImplementedError("no Windows, o pyautogui não rola na horizontal; use o Win32Backend")
        else:
            dx, dy = self._notches(dx, dy)
        if dy:
            self._g.vscroll(dy, _pause=False)
        if dx:
            self._g.hscroll(dx, _pause=False)


class CallbackBackend:
    """Para engines, jogos, Selenium, Playwright, testes... qualquer coisa."""

    def __init__(self, move: Callable[[int, int], None],
                 position: Optional[Callable[[], tuple[int, int]]] = None,
                 press: Optional[Callable[[str], None]] = None,
                 release: Optional[Callable[[str], None]] = None,
                 move_relative: Optional[Callable[[int, int], None]] = None,
                 scroll: Optional[Callable[[int, int], None]] = None):
        """``scroll(dx, dy)`` recebe ``dy > 0`` para cima; no navegador é o contrário, então
        passe ``-dy`` (ex.: ``lambda dx, dy: page.mouse.wheel(dx, -dy)``)."""
        self._move = move
        self._pos = position
        self._press = press
        self._release = release
        self._move_rel = move_relative
        self._scroll = scroll
        self._last = (0, 0)

    def position(self):
        return self._pos() if self._pos else self._last

    def move(self, x, y):
        self._last = (x, y)
        return self._move(x, y)

    def move_relative(self, dx, dy):
        if self._move_rel is None:
            raise NotImplementedError("passe move_relative= para usar o modo relativo")
        self._last = (self._last[0] + dx, self._last[1] + dy)
        return self._move_rel(dx, dy)

    def press(self, button="left"):
        if self._press:
            return self._press(button)

    def release(self, button="left"):
        if self._release:
            return self._release(button)

    def scroll(self, dx, dy):
        if self._scroll is None:
            raise NotImplementedError("passe scroll= para poder rolar a página")
        return self._scroll(dx, dy)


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


# time.sleep() pode acordar ~10 ms atrasado no macOS e, antes do Python 3.11, ~15,6 ms no
# Windows: os pontos (8 ms) sairiam em rajadas. Nesses casos, o trecho final da espera é ativo.
_COARSE_SLEEP = 0.016 if sys.platform == "darwin" or (
    sys.platform == "win32" and sys.version_info < (3, 11)) else 0.0


def _sleep_until(due: float) -> None:
    delay = due - time.perf_counter()
    if delay > _COARSE_SLEEP:
        time.sleep(delay - _COARSE_SLEEP)
    while time.perf_counter() < due:
        time.sleep(0)


def _wait_until(due: float, stopped: Optional[Callable[[], bool]] = None) -> None:
    """Espera até ``due``; se ``stopped()`` virar True no meio, lança :class:`MovementStopped`."""
    while stopped is not None:
        if stopped():
            raise MovementStopped("movimento interrompido por stop()")
        now = time.perf_counter()
        if due - now <= 0.03:
            break
        _sleep_until(now + 0.03)
    _sleep_until(due)


def play(path: Sequence[Point], backend: Backend, stopped: Optional[Callable[[], bool]] = None) -> None:
    """Reproduz a trajetória respeitando os tempos de cada ponto.

    ``stopped``: função consultada a cada ponto; True interrompe com :class:`MovementStopped`.
    """
    t0 = time.perf_counter()
    last = None
    for p in path:
        _wait_until(t0 + p.t, stopped)
        xy = (lround(p.x), lround(p.y))
        if xy != last:
            backend.move(*xy)
            last = xy


def play_relative(path: Sequence[Point], backend: Backend,
                  stopped: Optional[Callable[[], bool]] = None) -> None:
    """Reproduz a trajetória enviando deslocamentos relativos (raw input)."""
    t0 = time.perf_counter()
    for dx, dy, t in to_deltas(path):
        _wait_until(t0 + t, stopped)
        backend.move_relative(dx, dy)


class Mouse:
    """API de alto nível.

    >>> m = Mouse(profile="natural")                # base: vale para tudo
    >>> m.move_to(800, 400)
    >>> m.move_to(300, 200, profile="precise")      # só nesta linha
    >>> with m.using("fast", speed=1.3):            # só neste bloco
    ...     m.drag_to(1200, 420)
    >>> m.profile = "lazy"                          # troca a base daqui em diante

    A linha vence o bloco, que vence a base. Qualquer campo de :class:`Profile`
    também pode ser passado solto (``tremor_px=0``); ``speed`` multiplica e
    ``duration=0.4`` fixa o tempo do movimento em segundos.
    """

    def __init__(self, backend: Optional[Backend] = None,
                 profile: "Profile | str | None" = None, seed: Optional[int] = None,
                 relative: bool = False, **changes):
        """``profile`` e os campos soltos (``speed=1.2``, ``tremor_px=0``...) são a base.

        ``relative=True`` envia deslocamentos (mouse_event/SendInput relativo)
        em vez de posicionar o cursor — necessário em jogos com raw input,
        RDP e VMs, onde ``SetCursorPos`` é ignorado."""
        if isinstance(backend, (str, Profile)):
            raise TypeError("o 1º argumento é o backend; para o perfil use Mouse(profile=...)")
        self._blocks: list = []  # estilos dos blocos `using` ativos, do mais externo ao mais interno
        self.profile = self._apply(get_profile(profile), None, changes)
        self.backend = backend or default_backend()
        self.relative = relative
        self._seed = seed
        # Tempos de clique usam um sorteio próprio, para não mudar a sequência das trajetórias.
        self._timing = Rng(int.from_bytes(os.urandom(8), "little") if seed is None else seed ^ 0x5DEECE66D)
        #: Nº do clique em andamento: 2 no segundo de um clique duplo. Útil para APIs que pedem
        #: isso, como o Playwright: ``page.mouse.down(click_count=mouse.click_count)``.
        self.click_count = 1
        self._busy = 0
        self._stop = threading.Event()

    @property
    def profile(self) -> Profile:
        """Estilo base. Pode ser trocado a qualquer momento (nome ou :class:`Profile`);
        vale a partir do próximo movimento."""
        return self._profile

    @profile.setter
    def profile(self, value: "Profile | str | None") -> None:
        self._profile = get_profile(value)

    @staticmethod
    def _apply(base: Profile, profile: "Profile | str | None", changes: dict) -> Profile:
        p = base if profile is None else get_profile(profile)
        changes = {k: v for k, v in changes.items() if v is not None}
        if "speed" in changes:
            if "duration" in changes:
                raise ValueError("passe speed ou duration, não os dois")
            k = float(changes["speed"])
            changes["speed"] = p.speed * k
            if p.duration > 0.0 and k > 0.0:  # acelera também o tempo fixado por fora
                changes["duration"] = p.duration / k
        if "target_width" in changes:
            changes["target_width"] = max(1.0, float(changes["target_width"]))
        p = p.with_(**changes) if changes else p
        _validate_profile(p)
        return p

    def _style(self, profile: "Profile | str | None" = None, **changes) -> Profile:
        """Estilo efetivo agora: base, depois blocos, depois o que veio na linha."""
        p = self.profile
        for block_profile, block_changes in self._blocks:
            p = self._apply(p, block_profile, block_changes)
        return self._apply(p, profile, changes)

    @contextmanager
    def using(self, profile: "Profile | str | None" = None, **changes) -> "Iterator[Mouse]":
        """Estilo temporário: vale só dentro do ``with``, mesmo se der erro no meio.

        >>> with mouse.using("precise", speed=0.8):
        ...     mouse.click(300, 300)
        """
        self._style(profile, **changes)  # valida antes de entrar no bloco
        entry = (profile, changes)
        self._blocks.append(entry)
        try:
            yield self
        finally:
            self._blocks.pop()

    def _next_seed(self) -> Optional[int]:
        if self._seed is None:
            return None
        s = self._seed
        self._seed = (self._seed + 1) & 0xFFFFFFFFFFFFFFFF
        return s

    def path_to(self, x: float, y: float, target_width: Optional[float] = None,
                speed: Optional[float] = None, *, profile: "Profile | str | None" = None,
                **changes) -> list[Point]:
        """Só devolve os pontos até (x, y), sem mover."""
        style = self._style(profile, target_width=target_width, speed=speed, **changes)
        return generate_path(self.backend.position(), (x, y), style, self._next_seed())

    @contextmanager
    def _action(self):
        """Marca que há uma ação em andamento, que :meth:`stop` pode interromper."""
        if self._busy == 0:
            self._stop.clear()
        self._busy += 1
        try:
            yield
        finally:
            self._busy -= 1

    def stop(self) -> bool:
        """Interrompe a ação em andamento; chame de outra thread ou de um atalho de teclado.

        Quem chamou ``move_to``, ``click``, ``drag_to``, ``scroll``... recebe
        :class:`MovementStopped`: o clique que viria depois não acontece e o botão
        apertado por ``click``/``drag_to``/``hold`` é solto. Devolve False, sem efeito, se
        não houver nada em andamento.
        """
        if self._busy == 0:
            return False
        self._stop.set()
        return True

    def _run(self, path: Sequence[Point]) -> None:
        with self._action():
            (play_relative if self.relative else play)(path, self.backend, self._stop.is_set)

    def _pause(self, low: float, high: float) -> None:
        _wait_until(time.perf_counter() + self._timing.uniform(low, high), self._stop.is_set)

    def move_to(self, x: float, y: float, target_width: Optional[float] = None,
                speed: Optional[float] = None, *, profile: "Profile | str | None" = None,
                **changes) -> None:
        """Move até (x, y). ``target_width`` = tamanho do elemento em px.

        ``profile`` e campos soltos (``tremor_px=0``, ``duration=0.4``) valem só para
        este movimento.
        """
        self._run(self.path_to(x, y, target_width, speed, profile=profile, **changes))

    def move_through(self, points: Iterable[Sequence[float]], target_width: Optional[float] = None,
                     speed: Optional[float] = None, *, profile: "Profile | str | None" = None,
                     **changes) -> None:
        """Passa por todos os pontos sem parar em nenhum e termina no último.

        >>> mouse.move_through([(300, 200), (300, 420), (560, 420)])   # menu em cascata
        """
        style = self._style(profile, target_width=target_width, speed=speed, **changes)
        points = list(points)
        if not points:
            raise ValueError("passe pelo menos um ponto")
        self._run(generate_path_through([self.backend.position(), *points], style, self._next_seed()))

    def move_by(self, dx: float, dy: float, target_width: Optional[float] = None,
                speed: Optional[float] = None, *, profile: "Profile | str | None" = None,
                **changes) -> None:
        """Movimento relativo de (dx, dy) — ex.: alvo achado a partir do centro do FOV."""
        style = self._style(profile, target_width=target_width, speed=speed, **changes)
        path = generate_path((0, 0), (dx, dy), style, self._next_seed())
        if not self.relative:
            ox, oy = self.backend.position()
            path = [Point(p.x + ox, p.y + oy, p.t) for p in path]
        self._run(path)

    def press(self, button: str = "left") -> None:
        """Aperta e deixa apertado. Prefira :meth:`hold`, que solta sozinho."""
        self.backend.press(button)

    def release(self, button: str = "left") -> None:
        self.backend.release(button)

    @contextmanager
    def hold(self, button: str = "left") -> "Iterator[Mouse]":
        """Botão apertado só dentro do ``with``; solta mesmo se der erro no meio.

        >>> with mouse.hold():
        ...     mouse.move_through([(300, 200), (420, 260), (300, 320)])   # desenha
        """
        try:
            self.press(button)
            yield self
        finally:
            self.release(button)

    def drag_to(self, x: float, y: float, button: str = "left", **kw) -> None:
        """Arrasta da posição atual até (x, y) com ``button`` pressionado."""
        style = self._style(**kw)
        path = self.path_to(x, y, **kw)  # parâmetro inválido falha antes de apertar o botão
        with self._action(), self.hold(button):
            self._pause(style.click_hold_min, style.click_hold_max)
            self._run(path)
            self._pause(style.click_pause_min, style.click_pause_max)

    def click(self, x: Optional[float] = None, y: Optional[float] = None, button: str = "left",
              clicks: int = 1, **kw) -> None:
        """Move até (x, y) e clica. Sem coordenadas, clica onde o cursor já está.

        ``clicks=2`` é clique duplo; ``clicks=3``, triplo.
        """
        if (x is None) != (y is None):
            raise ValueError("passe x e y juntos, ou nenhum dos dois para clicar no lugar")
        if clicks < 1:
            raise ValueError(f"clicks deve ser >= 1, recebido {clicks}")
        style = self._style(**kw)
        with self._action():
            if x is not None:
                self.move_to(x, y, **kw)
                self._pause(style.click_pause_min, style.click_pause_max)
            try:
                with getattr(self.backend, "click_group", nullcontext)():
                    for n in range(1, clicks + 1):
                        if n > 1:
                            self._pause(style.click_gap_min, style.click_gap_max)
                        self.click_count = n
                        with self.hold(button):
                            self._pause(style.click_hold_min, style.click_hold_max)
            finally:
                self.click_count = 1

    def double_click(self, x: Optional[float] = None, y: Optional[float] = None, button: str = "left",
                     **kw) -> None:
        """O mesmo que ``click(x, y, clicks=2)``."""
        self.click(x, y, button, 2, **kw)

    def click_box(self, left, top: Optional[float] = None, width: Optional[float] = None,
                  height: Optional[float] = None, button: str = "left", clicks: int = 1, **kw) -> None:
        """Clica num elemento a partir da caixa dele: ``left, top, width, height`` ou a caixa
        inteira, como o ``bounding_box()`` do Playwright e o ``locateOnScreen()`` do pyautogui.

        O ponto varia a cada clique, sempre dentro da caixa, e o cuidado na chegada sai
        do tamanho dela.
        """
        if top is None and width is None and height is None:
            if left is None:
                raise ValueError("caixa vazia: o elemento não foi encontrado ou não está visível")
            if isinstance(left, Mapping):
                left = [left[k] for k in ("x", "y", "width", "height")]
            left, top, width, height = left
        x, y = point_in_box(left, top, width, height, self._timing.next_u64())
        self.click(x, y, button, clicks, **{"target_width": min(width, height), "end_spread": 0.0, **kw})

    def scroll(self, amount: float, horizontal: bool = False, *,
               profile: "Profile | str | None" = None, **changes) -> None:
        """Rola onde o cursor está: positivo sobe, negativo desce; 120 = um "clique" da rodinha.

        Com ``horizontal=True``, positivo vai para a direita. ``duration=1.5`` fixa o tempo total.
        """
        steps = generate_scroll(amount, self._style(profile, **changes), self._timing.next_u64())
        with self._action():
            t0 = time.perf_counter()
            for d, t in steps:
                _wait_until(t0 + t, self._stop.is_set)
                self.backend.scroll(*((d, 0) if horizontal else (0, d)))

    def tracker(self, start: Optional[Sequence[float]] = None,
                target_width: Optional[float] = None,
                speed: Optional[float] = None,
                lead: float = 1.0) -> Tracker:
        """Cria um :class:`Tracker` para perseguir um alvo em movimento."""
        pos = (0.0, 0.0) if (start is None and self.relative) else (start or self.backend.position())
        return Tracker(pos, self._style(target_width=target_width, speed=speed), self._next_seed(), lead=lead)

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
