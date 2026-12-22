"""Quatro jeitos de escolher o estilo do movimento: base, linha, bloco e tecla.

    pip install pynput
    python python/examples/styles.py

ATENÇÃO: este exemplo move o mouse de verdade (não clica).
F8 alterna entre o estilo base e o "precise". ESC encerra.
"""

import threading

from pynput import keyboard

from mousenoise import PROFILES, Mouse

# 1) BASE: vale para o projeto inteiro. Dá para criar um estilo com nome próprio.
PROFILES["meu"] = PROFILES["natural"].with_(arc_strength=0.18, end_spread=0.5)
mouse = Mouse(profile="meu", speed=1.2)
base = mouse.profile

stop = threading.Event()


def on_press(key):
    # 4) TECLA: troca a base com o programa rodando; vale a partir do próximo movimento.
    if key == keyboard.Key.f8:
        mouse.profile = base if mouse.profile == PROFILES["precise"] else "precise"
        print("estilo:", "base" if mouse.profile == base else "precise")
    elif key == keyboard.Key.esc:
        stop.set()


keyboard.Listener(on_press=on_press).start()

corners = [(400, 300), (900, 300), (900, 600), (400, 600)]
while not stop.is_set():
    for i, (x, y) in enumerate(corners):
        if stop.is_set():
            break
        if i == 0:
            mouse.move_to(x, y, profile="fast")       # 2) LINHA: só este movimento
        elif i == 1:
            with mouse.using(speed=0.7, tremor_px=1): # 3) BLOCO: tudo aqui dentro
                mouse.move_to(x, y)
        else:
            mouse.move_to(x, y)                       # estilo base
