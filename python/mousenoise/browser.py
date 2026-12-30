"""Ligações prontas com Playwright e Selenium. O mouse do computador fica livre."""

from __future__ import annotations

import inspect
import time
from contextlib import contextmanager

from .aio import AsyncMouse
from .mouse import CallbackBackend, Mouse


def _playwright(kind, page, kw):
    if inspect.iscoroutinefunction(page.mouse.move) != (kind is AsyncMouse):
        raise TypeError("use playwright_mouse com playwright.sync_api e "
                        "async_playwright_mouse com playwright.async_api")
    mouse = kind(CallbackBackend(
        move=page.mouse.move,
        press=lambda button: page.mouse.down(button=button, click_count=mouse.click_count),
        release=lambda button: page.mouse.up(button=button, click_count=mouse.click_count),
        scroll=lambda dx, dy: page.mouse.wheel(dx, -dy),  # no navegador, positivo desce
    ), **kw)
    return mouse


def playwright_mouse(page, **kw) -> Mouse:
    """Mouse de uma página do Playwright (``playwright.sync_api``).

    ``kw``: os mesmos de :class:`Mouse` (``profile="precise"``, ``speed=1.2``, ``seed=42``...).

    >>> mouse = playwright_mouse(page)
    >>> mouse.click_box(page.locator("button").bounding_box())
    """
    return _playwright(Mouse, page, kw)


def async_playwright_mouse(page, **kw) -> AsyncMouse:
    """Mouse de uma página do Playwright (``playwright.async_api``).

    >>> mouse = async_playwright_mouse(page)
    >>> await mouse.click_box(await page.locator("button").bounding_box())
    """
    return _playwright(AsyncMouse, page, kw)


class SeleniumBackend:
    """Mouse de um WebDriver. As coordenadas são da área visível da página."""

    _BUTTONS = {"left": 0, "middle": 1, "right": 2}

    def __init__(self, driver):
        from selenium.webdriver.common.actions.action_builder import ActionBuilder

        # duration=0: sem isso, o Selenium leva 250 ms em cada ponto do caminho.
        self._actions = ActionBuilder(driver, duration=0)
        self._driver = driver
        self._last = (0, 0)
        self._size = None
        self._since = None  # instante do último evento, dentro de um grupo de cliques

    def _measure(self):
        self._size = self._driver.execute_script("return [window.innerWidth, window.innerHeight]")

    def position(self):
        self._measure()  # chamado no começo de cada movimento: a janela pode ter mudado
        return self._last

    def move(self, x, y):
        if self._size is None:
            self._measure()
        # O WebDriver dá erro fora da janela, e a curva pode passar um pouco da borda.
        self._last = tuple(min(max(int(v), 0), int(size) - 1) for v, size in zip((x, y), self._size))
        self._actions.pointer_action.move_to_location(*self._last)
        self._actions.perform()

    def move_relative(self, dx, dy):
        self.move(self._last[0] + dx, self._last[1] + dy)

    def press(self, button="left"):
        self._send("pointer_down", button)

    def release(self, button="left"):
        self._send("pointer_up", button)

    def _send(self, event, button):
        if button not in self._BUTTONS:
            raise ValueError(f"Botão desconhecido {button!r}. Opções: {sorted(self._BUTTONS)}")
        pointer = self._actions.pointer_action
        if self._since is not None:
            now = time.perf_counter()
            pointer.pause(now - self._since)
            self._since = now
        getattr(pointer, event)(self._BUTTONS[button])
        if self._since is None:
            self._actions.perform()

    @contextmanager
    def click_group(self):
        """O WebDriver só reconhece um clique duplo se os cliques forem num envio só."""
        self._since = time.perf_counter()
        try:
            yield
        except BaseException:
            self._actions.pointer_action.source.actions = []  # interrompido: não envia nada
            raise
        else:
            self._actions.perform()
        finally:
            self._since = None

    def scroll(self, dx, dy):
        self._actions.wheel_action.scroll(*self._last, dx, -dy)  # no navegador, positivo desce
        self._actions.perform()


def selenium_mouse(driver, **kw) -> Mouse:
    """Mouse de um WebDriver do Selenium 4.

    >>> mouse = selenium_mouse(driver)
    >>> mouse.click_box(element_box(driver.find_element("css selector", "button")))
    """
    return Mouse(SeleniumBackend(driver), **kw)


def element_box(element) -> dict:
    """Caixa de um elemento do Selenium na área visível, para usar com ``click_box``.

    ``element.rect`` não serve: ele conta a partir do topo da página, e não da tela.
    """
    return element.parent.execute_script(
        "const r = arguments[0].getBoundingClientRect();"
        "return {x: r.x, y: r.y, width: r.width, height: r.height}", element)
