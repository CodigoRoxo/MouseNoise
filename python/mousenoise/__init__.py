"""MouseNoise — movimento de mouse humanizado. Ver SPEC.md para o algoritmo."""

from .mouse import (Backend, CallbackBackend, Mouse, PyAutoGUIBackend, PynputBackend,
                    Win32Backend, default_backend, play, play_relative)
from .noise import Noise1D, Rng
from .path import HandMonitor, Point, Tracker, generate_path, to_deltas
from .profile import PROFILES, Profile, get_profile

__version__ = "0.1.0"
__all__ = [
    "Backend", "CallbackBackend", "Mouse", "PyAutoGUIBackend", "PynputBackend", "Win32Backend",
    "default_backend", "play", "play_relative", "Noise1D", "Rng", "HandMonitor", "Point", "Tracker",
    "generate_path", "to_deltas", "PROFILES", "Profile", "get_profile",
]
