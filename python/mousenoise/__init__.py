"""MouseNoise — movimento de mouse humanizado. Ver SPEC.md para o algoritmo."""

from .aio import AsyncMouse
from .browser import async_playwright_mouse, element_box, playwright_mouse, selenium_mouse
from .mouse import (Backend, CallbackBackend, Mouse, MovementStopped, PyAutoGUIBackend,
                    PynputBackend, Win32Backend, default_backend, play, play_relative)
from .noise import Noise1D, Rng
from .path import (HandMonitor, Point, ScrollStep, Tracker, generate_path, generate_path_through,
                   generate_scroll, point_in_box, to_deltas)
from .profile import PROFILES, Profile, get_profile

__version__ = "0.6.0"
__all__ = [
    "AsyncMouse", "playwright_mouse", "async_playwright_mouse", "selenium_mouse", "element_box",
    "Backend", "CallbackBackend", "Mouse", "MovementStopped", "PyAutoGUIBackend", "PynputBackend",
    "Win32Backend", "default_backend", "play", "play_relative", "Noise1D", "Rng", "HandMonitor", "Point",
    "ScrollStep", "Tracker", "generate_path", "generate_path_through", "generate_scroll", "point_in_box",
    "to_deltas", "PROFILES", "Profile", "get_profile",
]
