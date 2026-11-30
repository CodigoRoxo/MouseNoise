"""Gera as imagens da documentação (SVG puro, sem dependências) em docs/.

    python python/examples/visualize.py
"""

import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))

from mousenoise import PROFILES, Tracker, generate_path  # noqa: E402

DOCS = ROOT / "docs"
INK, RED, BLUE, GRAY = "#111", "#d33", "#2466d1", "#bbb"
FONT = 'font-family="Segoe UI, Helvetica, Arial, sans-serif"'


class Svg:
    def __init__(self, w, h, title=None):
        self.w, self.h = w, h
        self.parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
                      f'<rect width="{w}" height="{h}" rx="12" fill="#fff"/>']
        if title:
            self.text(24, 36, title, 20, INK, bold=True)

    def text(self, x, y, s, size=14, color="#444", bold=False, anchor="start"):
        w = ' font-weight="600"' if bold else ""
        self.parts.append(f'<text x="{x}" y="{y}" {FONT} font-size="{size}" fill="{color}"{w} '
                          f'text-anchor="{anchor}">{s}</text>')

    def path(self, pts, color, width=1.8, dots=0, dash="", f=lambda x, y: (x, y)):
        xy = [f(p.x, p.y) for p in pts]
        d = " ".join(f"{x:.2f},{y:.2f}" for x, y in xy)
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{width}" '
                          f'stroke-linecap="round" stroke-linejoin="round"{extra}/>')
        if dots:
            self.parts += [f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{dots}" fill="{color}"/>' for x, y in xy]

    def dot(self, x, y, r, color, ring=False):
        fill = 'fill="none" stroke-width="2" stroke' if ring else "fill"
        self.parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" {fill}="{color}"/>')

    def raw(self, s):
        self.parts.append(s)

    def save(self, name):
        DOCS.mkdir(exist_ok=True)
        (DOCS / name).write_text("\n".join(self.parts + ["</svg>"]), encoding="utf-8")
        print("docs/" + name)


def zoom(cx, cy, k, ox, oy):
    return lambda x, y: (ox + (x - cx) * k, oy + (y - cy) * k)


def preview():
    s = Svg(1000, 600, "MouseNoise — trajetórias humanizadas")
    moves = [((80, 90), (480, 90)), ((560, 190), (920, 110)), ((480, 240), (90, 240)),
             ((80, 350), (930, 290)), ((540, 450), (930, 330)), ((470, 465), (90, 465))]
    for i, (a, b) in enumerate(moves):
        s.path(generate_path(a, b, "robotic", i), GRAY, 1, dash="4 4")
        for k, (prof, col) in enumerate([("natural", INK), ("fast", RED)]):
            pts = generate_path(a, b, prof, seed=100 + i * 10 + k)
            s.path(pts, col, 1.6)
            s.path(pts[::3], col, 0, dots=1.4)
    s.text(24, 584, "preto: natural · vermelho: fast · tracejado: linha reta robótica · pontos = amostras no tempo", 13)
    s.save("preview.svg")


def variety():
    s = Svg(1000, 330, "Nunca igual: 25 movimentos do mesmo ponto A ao mesmo ponto B")
    a, b = (90, 175), (910, 175)
    for seed in range(25):
        s.path(generate_path(a, b, "natural", seed), f"hsl({seed * 14}, 65%, 45%)", 1.3)
    s.path(generate_path(a, b, "robotic", 0), INK, 1.2, dash="5 5")
    s.dot(*a, 6, INK)
    s.dot(*b, 9, INK, ring=True)
    s.text(a[0], a[1] + 30, "A", 16, INK, True, "middle")
    s.text(b[0], b[1] + 34, "B", 16, INK, True, "middle")
    s.text(24, 312, "Cada seed gera um arco, uma ondulação e uma chegada diferentes — mas sempre termina exatamente em B.", 13)
    s.save("variety.svg")


def profiles():
    names = list(PROFILES)
    s = Svg(1000, 120 + 90 * len(names), "Perfis")
    for i, name in enumerate(names):
        y = 100 + i * 90
        pts = generate_path((180, y + 25), (940, y), name, seed=7)
        s.text(24, y + 18, name, 16, INK, True)
        s.text(24, y + 38, f"{pts[-1].t:.2f}s · {len(pts)} pts", 12)
        s.path(pts, [INK, BLUE, RED, "#8a5cd1", "#888"][i % 5], 1.6, dots=1.3)
    s.save("profiles.svg")


def hook():
    s = Svg(1000, 470, "A curvinha no final do arraste")
    p = PROFILES["natural"].with_(overshoot_chance=0, hook_chance=1, hook_min_px=6, hook_max_px=9, tremor_px=0.3)
    s.text(24, 62, "Igual à mão humana: na chegada, o cursor dá uma leve virada pra cima ou pra baixo.", 13)
    for i, seed in enumerate([3, 8, 11, 21]):
        y = 120 + i * 85
        dirx = 1 if i % 2 == 0 else -1
        a, b = ((60, y + 30), (560, y)) if dirx > 0 else ((560, y), (60, y + 30))
        pts = generate_path(a, b, p, seed)
        s.path(pts, INK, 1.8)
        s.raw(f'<path d="M{(a[0] + b[0]) / 2 - 30 * dirx},{max(a[1], b[1]) + 32} h{60 * dirx}" '
              f'stroke="{RED}" stroke-width="2" marker-end="url(#ah)"/>')
        # zoom no final
        f = zoom(b[0], b[1], 6, 800, y + 15)
        tail = [q for q in pts if math.hypot(q.x - b[0], q.y - b[1]) < 22]
        s.path(tail, INK, 1.8, dots=2.2, f=f)
        s.dot(*f(*b), 7, RED, ring=True)
    s.raw('<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
          f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{RED}"/></marker></defs>')
    s.raw('<line x1="660" y1="90" x2="660" y2="450" stroke="#eee" stroke-width="2"/>')
    s.text(830, 100, "zoom 6× na chegada", 13, "#666", anchor="middle")
    s.save("hook.svg")


def overshoot():
    s = Svg(1000, 430, "Overshoot: passa do alvo e volta corrigindo")
    p = PROFILES["natural"].with_(overshoot_chance=1, overshoot_min_px=10, overshoot_max_px=16)
    a, b = (70, 330), (560, 150)
    for seed, col in [(1, INK), (2, BLUE), (5, RED)]:
        pts = generate_path(a, b, p, seed)
        s.path(pts, col, 1.6)
        f = zoom(b[0], b[1], 7, 810, 240)
        s.path([q for q in pts if math.hypot(q.x - b[0], q.y - b[1]) < 24], col, 1.8, dots=2.2, f=f)
    s.dot(*b, 7, RED, ring=True)
    s.dot(810, 240, 9, RED, ring=True)
    s.text(810, 400, "zoom 7× no alvo", 13, "#666", anchor="middle")
    s.text(24, 400, "Movimentos longos às vezes passam alguns px e fazem um sub-movimento curto de correção.", 13)
    s.save("overshoot.svg")


def velocity():
    s = Svg(1000, 420, "Perfil de velocidade")
    x0, y0, w, h = 70, 350, 880, 270
    s.raw(f'<line x1="{x0}" y1="{y0}" x2="{x0 + w}" y2="{y0}" stroke="#999"/>'
          f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y0 - h}" stroke="#999"/>')
    series = []
    for prof, col in [("natural", INK), ("fast", RED), ("robotic", GRAY)]:
        pts = generate_path((0, 0), (900, 0), prof, seed=4)
        v = [(b.t, math.hypot(b.x - a.x, b.y - a.y) / (b.t - a.t)) for a, b in zip(pts, pts[1:])]
        series.append((prof, col, v))
    tmax = max(v[-1][0] for _, _, v in series)
    vmax = max(max(q[1] for q in v) for _, _, v in series)
    for prof, col, v in series:
        pts = [type("P", (), {"x": x0 + t / tmax * w, "y": y0 - sp / vmax * h})() for t, sp in v]
        s.path(pts, col, 2)
    s.text(x0 + w, y0 + 24, "tempo →", 13, "#666", anchor="end")
    s.text(x0 + 6, y0 - h - 8, "↑ velocidade", 13, "#666")
    s.text(560, 120, "■ natural", 14, INK, True)
    s.text(560, 142, "■ fast", 14, RED, True)
    s.text(560, 164, "■ robotic", 14, "#999", True)
    s.text(24, 400, "Acelera rápido e freia devagar (pico antes da metade), com ruído e intervalos irregulares.", 13)
    s.save("velocity.svg")


def tracking():
    s = Svg(1000, 420, "Alvo em movimento: preservação de velocidade + ponto futuro")
    tr = Tracker((80, 320), "natural", seed=42)
    dt = 1.0 / tr.profile.sample_rate
    gx, gy = 540.0, 140.0
    target_pts = [type("P", (), {"x": gx, "y": gy})()]
    cursor_pts = [type("P", (), {"x": 80.0, "y": 320.0})()]
    aim_pts = []
    for step in range(1, 145):
        if 22 <= step < 95:
            gx += 420.0 * dt
            gy += 210.0 * dt
        pt = tr.step((gx, gy), dt)
        cursor_pts.append(pt)
        target_pts.append(type("P", (), {"x": gx, "y": gy})())
        if step == 35:
            ax, ay = tr.predicted_target()
            aim_pts = (pt, type("P", (), {"x": gx, "y": gy})(), type("P", (), {"x": ax, "y": ay})())
    s.path(target_pts, RED, 2.0, dash="6 4")
    s.path(cursor_pts, INK, 2.0)
    s.path(cursor_pts[::3], INK, 0, dots=1.8)
    s.dot(80, 320, 6, INK)
    s.dot(540, 140, 6, RED, ring=True)
    s.dot(gx, gy, 8, RED, ring=True)
    if aim_pts:
        c_pt, g_pt, a_pt = aim_pts
        s.dot(a_pt.x, a_pt.y, 5, BLUE, ring=True)
        s.path([c_pt, a_pt], BLUE, 1.2, dash="3 3")
        s.text(a_pt.x + 10, a_pt.y - 8, "ponto futuro predito", 12, BLUE, True)
    s.text(80, 348, "início", 13, INK, True, "middle")
    s.text(540, 122, "alvo inicial (começa a andar em t=0.18s)", 13, RED, True, "middle")
    s.text(gx, gy + 26, "parada do alvo", 13, RED, True, "middle")
    s.text(24, 398, "Preto: cursor (preserva velocidade ao redirecionar) · Vermelho: trajetória do alvo · Azul: ponto futuro", 13)
    s.save("tracking.svg")


def rcs():
    s = Svg(1000, 560, "MouseNoise — Só RCS (arraste pra baixo) e Move + RCS combinados")
    s.text(24, 66, "1) Só RCS (arraste contínuo para baixo — zoom 4× na oscilação horizontal)", 15, INK, True)

    # Coluna esquerda: 4 exemplos de Só RCS (vertical com zoom horizontal 4x para ver a ondulação orgânica)
    for i, x_col in enumerate([85, 195, 305, 415]):
        y_top, y_bot = 100, 480
        s.path([type("P", (), {"x": x_col, "y": y_top})(),
                type("P", (), {"x": x_col, "y": y_bot})()], GRAY, 1.0, dash="4 4")
        s.dot(x_col, y_top, 4, INK)
        for k, (prof, col) in enumerate([("natural", INK), ("fast", RED)]):
            tr = Tracker((0, 0), prof, seed=20 + i * 7 + k)
            pts = [type("P", (), {"x": x_col, "y": y_top})()]
            for _ in range(110):
                p = tr.step((0, 0), 0.008, drift=(0.0, 430.0))
                pts.append(type("P", (), {"x": x_col + p.x * 4.0, "y": y_top + p.y})())
            s.path(pts, col, 1.6)
            s.path(pts[::4], col, 0, dots=1.4)

    s.raw('<line x1="490" y1="52" x2="490" y2="515" stroke="#eee" stroke-width="2"/>')
    s.text(520, 66, "2) Move até o alvo + RCS ao mesmo tempo", 15, INK, True)

    # Coluna direita: 3 exemplos de Move pro alvo + RCS puxando pra baixo simultaneamente
    combos = [
        ((530, 120), (880, 105), (0.0, 120.0)),
        ((940, 270), (560, 250), (0.0, 135.0)),
        ((530, 410), (910, 380), (25.0, 145.0)),
    ]
    for i, (start, target, drift) in enumerate(combos):
        # Linha tracejada robótica (puxo reto pro alvo + descida do drift)
        tr_rob = Tracker(start, "robotic", seed=1)
        rob_pts = [type("P", (), {"x": start[0], "y": start[1]})()]
        for _ in range(95):
            rob_pts.append(tr_rob.step(target, 0.008, drift=drift))
        s.path(rob_pts, GRAY, 1.0, dash="4 4")
        s.dot(*start, 4.5, INK)
        s.dot(*target, 5.5, BLUE, ring=True)
        s.text(target[0] + 10, target[1] + 4, "alvo inicial", 11, BLUE)
        s.dot(rob_pts[-1].x, rob_pts[-1].y, 6, RED, ring=True)
        s.text(rob_pts[-1].x + 10, rob_pts[-1].y + 4, "alvo + RCS", 11, RED)

        for k, (prof, col) in enumerate([("natural", INK), ("fast", RED)]):
            tr = Tracker(start, prof, seed=50 + i * 11 + k)
            pts = [type("P", (), {"x": start[0], "y": start[1]})()]
            for _ in range(95):
                pts.append(tr.step(target, 0.008, drift=drift))
            s.path(pts, col, 1.6)
            s.path(pts[::4], col, 0, dots=1.4)

    s.text(24, 540, "preto: natural · vermelho: fast · tracejado: robótico · azul: ponto do alvo sem RCS · pontos = amostras no tempo", 13)
    s.save("rcs.svg")


if __name__ == "__main__":
    preview(); variety(); profiles(); hook(); overshoot(); velocity(); tracking(); rcs()
