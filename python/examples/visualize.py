"""Gera as imagens da documentação (SVG puro, sem dependências) em docs/.

    python python/examples/visualize.py
"""

import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))

from mousenoise import PROFILES, Tracker, generate_path, generate_path_through, generate_scroll  # noqa: E402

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
    p = PROFILES["natural"].with_(overshoot_chance=0, undershoot_chance=0, hook_chance=1, hook_min_px=6, hook_max_px=9, tremor_px=0.3)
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
    s.text(840, 100, "■ natural", 14, INK, True)
    s.text(840, 122, "■ fast", 14, RED, True)
    s.text(840, 144, "■ robotic", 14, "#999", True)
    s.text(24, 400, "Acelera rápido e freia devagar (pico antes da metade), com ruído e intervalos irregulares.", 13)
    s.save("velocity.svg")


def speed():
    s = Svg(1000, 560, "A velocidade muda o caminho")
    s.text(24, 62, "Rápido: mais reto e limpo. Devagar: mais ondulado e trêmulo. Oito movimentos natural em cada linha.", 13)
    for sp, col, y in [(0.4, "#8a5cd1", 165), (1, INK, 300), (2, BLUE, 415), (4, RED, 505)]:
        a, b = (190, y), (940, y)
        runs = [generate_path(a, b, "natural", seed, speed=sp) for seed in range(8)]
        for pts in runs:
            s.path(pts, col, 1.2)
        s.text(24, y - 2, f"speed={sp}", 16, col, True)
        s.text(24, y + 18, f"~{sum(p[-1].t for p in runs) / len(runs):.2f} s", 13)
        s.dot(*a, 5, INK)
        s.dot(*b, 7, INK, ring=True)
    s.save("speed.svg")


def through():
    s = Svg(1000, 430, "Passar por vários pontos sem parar")
    s.text(24, 62, "move_through: o cursor toca em cada ponto e só reduz nas viradas. Pontos mais juntos = mais devagar.", 13)
    menu = [(60, 120), (230, 120), (230, 290), (430, 290)]
    for (x, y), label in zip(menu, ["início", "1", "2", "3"]):
        s.raw(f'<rect x="{x - 46}" y="{y - 14}" width="92" height="28" rx="6" fill="#f4f6fa" stroke="#dde3ee"/>')
        s.text(x, y - 22 if label == "1" else y + 34, label, 13, "#666", anchor="middle")
    for seed, col in [(3, INK), (8, BLUE), (14, RED)]:
        pts = generate_path_through(menu, "natural", seed, target_width=28)
        s.path(pts, col, 1.3, dots=1.7)
    s.text(245, 385, "menu em cascata: 3 seeds", 13, "#666", anchor="middle")
    s.raw('<line x1="520" y1="85" x2="520" y2="395" stroke="#eee" stroke-width="2"/>')
    star = []
    for i in range(11):
        r, a = (125, 52)[i % 2], -math.pi / 2 + i * math.pi / 5
        star.append((765 + r * math.cos(a), 235 + r * math.sin(a)))
    s.path(generate_path_through(star, "precise", 5), INK, 1.6, dots=1.6)
    for x, y in star:
        s.dot(x, y, 6, RED, ring=True)
    s.text(765, 385, "desenho com o botão apertado: with mouse.hold()", 13, "#666", anchor="middle")
    s.save("through.svg")


def scroll():
    s = Svg(1000, 300, "Rolagem: toques em sequência, com pausa para o dedo voltar")
    s.text(24, 62, "Cada traço é um toque da rodinha em mouse.scroll(-2400): 20 toques.", 13)
    styles = [("natural", INK), ("precise", BLUE), ("fast", RED), ("robotic", "#999")]
    runs = [(name, col, generate_scroll(-2400, name, seed=6)) for name, col in styles]
    longest = max(st[-1].t for _, _, st in runs)
    for i, (name, col, steps) in enumerate(runs):
        y = 100 + i * 45
        s.text(24, y + 5, name, 15, col, True)
        s.raw(f'<line x1="130" y1="{y}" x2="930" y2="{y}" stroke="#eee" stroke-width="2"/>')
        for q in steps:
            x = 130 + 800 * q.t / longest
            s.raw(f'<line x1="{x:.1f}" y1="{y - 11}" x2="{x:.1f}" y2="{y + 11}" stroke="{col}" stroke-width="3" '
                  'stroke-linecap="round"/>')
        s.text(976, y + 5, f"{steps[-1].t:.1f} s", 13, "#666", anchor="end")
    s.text(130, 282, "tempo →", 13, "#666")
    s.save("scroll.svg")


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
    s.text(24, 66, "1) Só RCS — arraste pra baixo (zoom 4× horizontal)", 14, INK, True)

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
    s.text(520, 66, "2) Alvo em movimento (B → Bf) + RCS ao mesmo tempo", 14, INK, True)

    # Caso 1 (topo direito): igual ao desenho — sai de A até a cabeça B; em B o inimigo anda
    # para a direita (B -> Bf) enquanto o tiro sobe (Recoil ↑) e o mouse faz Move + RCS na diagonal!
    s.text(520, 92, "a) Puxa A → B e acompanha o inimigo andando (B → Bf) + RCS", 12, "#555", True)
    a1 = (530.0, 215.0)
    b1 = (640.0, 145.0)
    dt = 0.008
    # Trajetória da cabeça do inimigo na tela (B -> Bf)
    bf1 = (b1[0] + 340.0 * dt * 80, b1[1])
    s.path([type("P", (), {"x": b1[0], "y": b1[1]})(),
            type("P", (), {"x": bf1[0], "y": bf1[1]})()], "#2a9d4a", 2.0, dash="5 4")
    # Seta de Recoil para cima em B
    s.raw(f'<line x1="{b1[0]}" y1="{b1[1] - 10}" x2="{b1[0]}" y2="{b1[1] - 42}" '
          f'stroke="{RED}" stroke-width="1.8"/>'
          f'<polygon points="{b1[0]},{b1[1] - 48} {b1[0] - 4},{b1[1] - 39} {b1[0] + 4},{b1[1] - 39}" fill="{RED}"/>')
    s.text(b1[0] + 8, b1[1] - 32, "Recoil ↑", 11, RED, True)

    for k, (prof, col, w, dash) in enumerate([("robotic", GRAY, 1.1, "4 4"),
                                              ("natural", INK, 1.8, ""),
                                              ("fast", RED, 1.6, "")]):
        tr = Tracker(a1, prof, seed=42 + k)
        bx, by = b1
        pts = [type("P", (), {"x": a1[0], "y": a1[1]})()]
        for step in range(1, 105):
            if step < 25:
                pts.append(tr.step((bx, by), dt, drift=(0.0, 0.0)))
            else:
                bx += 340.0 * dt
                pts.append(tr.step((bx, by), dt, drift=(0.0, 165.0)))
        s.path(pts, col, w, dash=dash)
        if prof != "robotic":
            s.path(pts[::4], col, 0, dots=1.4)

    s.dot(*a1, 5, INK)
    s.text(a1[0], a1[1] + 18, "A", 13, INK, True, "middle")
    s.dot(*b1, 6, "#2a9d4a", ring=True)
    s.text(b1[0] - 12, b1[1] - 8, "B", 13, "#2a9d4a", True, "middle")
    s.dot(*bf1, 6, "#2a9d4a", ring=True)
    s.text(bf1[0] + 16, bf1[1] + 4, "Bf (inimigo)", 12, "#2a9d4a", True)
    s.text(755, 252, "Move (→) + RCS (↓) simultâneos", 12, INK, True)

    # Caso 2 (baixo direito): já atirando desde o ponto A enquanto o alvo anda de B para Bf
    s.text(520, 315, "b) Já atirando desde A enquanto o alvo se move (B → Bf)", 12, "#555", True)
    a2 = (530.0, 385.0)
    b2 = (630.0, 345.0)
    bf2 = (b2[0] + 310.0 * dt * 95, b2[1])
    s.path([type("P", (), {"x": b2[0], "y": b2[1]})(),
            type("P", (), {"x": bf2[0], "y": bf2[1]})()], "#2a9d4a", 2.0, dash="5 4")

    for k, (prof, col, w, dash) in enumerate([("robotic", GRAY, 1.1, "4 4"),
                                              ("natural", INK, 1.8, ""),
                                              ("fast", RED, 1.6, "")]):
        tr = Tracker(a2, prof, seed=77 + k)
        bx, by = b2
        pts = [type("P", (), {"x": a2[0], "y": a2[1]})()]
        for step in range(1, 96):
            bx += 310.0 * dt
            pts.append(tr.step((bx, by), dt, drift=(0.0, 155.0)))
        s.path(pts, col, w, dash=dash)
        if prof != "robotic":
            s.path(pts[::4], col, 0, dots=1.4)

    s.dot(*a2, 5, INK)
    s.text(a2[0], a2[1] + 18, "A", 13, INK, True, "middle")
    s.dot(*b2, 6, "#2a9d4a", ring=True)
    s.text(b2[0], b2[1] - 10, "B", 13, "#2a9d4a", True, "middle")
    s.dot(*bf2, 6, "#2a9d4a", ring=True)
    s.text(bf2[0] + 14, bf2[1] + 4, "Bf", 12, "#2a9d4a", True)
    s.text(745, 495, "Puxa A→B já acompanhando Bf (→) + RCS (↓)", 12, INK, True)

    s.text(24, 540, "preto: natural · vermelho: fast · tracejado: robótico · verde: movimento do alvo (B → Bf) · pontos = amostras no tempo", 13)
    s.save("rcs.svg")


if __name__ == "__main__":
    preview(); variety(); profiles(); hook(); overshoot(); velocity(); speed(); through(); scroll()
    tracking(); rcs()
