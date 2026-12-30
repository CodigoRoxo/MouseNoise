"""Pré-visualização: desenha o movimento de um estilo num SVG, sem mexer no mouse.

    python -m mousenoise
    python -m mousenoise --profile precise --speed 2 --set tremor_px=0
    python -m mousenoise 100,300 500,100 900,300 --width 40 -o menu.svg
"""

from __future__ import annotations

import argparse
import pathlib
import sys
import webbrowser

from .path import generate_path_through
from .profile import PROFILES

COLORS = ["#111", "#d33", "#2466d1", "#2a9d4a", "#8a5cd1", "#d9822b", "#0f8b8d", "#888"]


def _point(text: str):
    try:
        x, y = map(float, text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} não é um ponto; use x,y (ex.: 100,300)")
    return x, y


def _field(text: str):
    name, _, value = text.partition("=")
    try:
        return name.strip(), float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} não é um ajuste; use campo=número (ex.: tremor_px=0)")


def draw(paths, points, title: str) -> str:
    """SVG com os caminhos; cada ponto desenhado é uma posição enviada ao mouse."""
    every = [(q.x, q.y) for path in paths for q in path] + points
    x0, y0 = min(x for x, _ in every) - 40, min(y for _, y in every) - 70
    x1, y1 = max(x for x, _ in every) + 40, max(y for _, y in every) + 40
    w, h = max(x1 - x0, 420), y1 - y0
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:.1f} {y0:.1f} {w:.1f} {h:.1f}" '
           f'width="{w:.0f}" height="{h:.0f}">',
           f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w:.1f}" height="{h:.1f}" fill="#fff"/>',
           f'<text x="{x0 + 20:.1f}" y="{y0 + 30:.1f}" font-family="Segoe UI, Helvetica, Arial, sans-serif" '
           f'font-size="15" fill="#444">{title}</text>']
    for i, path in enumerate(paths):
        color = COLORS[i % len(COLORS)]
        line = " ".join(f"{q.x:.2f},{q.y:.2f}" for q in path)
        out.append(f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="1.3"/>')
        out += [f'<circle cx="{q.x:.2f}" cy="{q.y:.2f}" r="1.6" fill="{color}"/>' for q in path]
    out += [f'<circle cx="{x}" cy="{y}" r="7" fill="none" stroke="#d33" stroke-width="2"/>' for x, y in points]
    return "\n".join(out + ["</svg>\n"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="mousenoise", formatter_class=argparse.RawDescriptionHelpFormatter,
                                 description=__doc__)
    ap.add_argument("points", nargs="*", type=_point, metavar="x,y", help="partida, passagens e chegada")
    ap.add_argument("-p", "--profile", default="natural", choices=sorted(PROFILES))
    ap.add_argument("-s", "--speed", type=float, help="2 = metade do tempo")
    ap.add_argument("-d", "--duration", type=float, help="tempo total, em segundos")
    ap.add_argument("-w", "--width", type=float, help="tamanho do alvo, em px (target_width)")
    ap.add_argument("--set", dest="fields", action="append", type=_field, default=[], metavar="campo=número",
                    help="qualquer campo do perfil; pode repetir")
    ap.add_argument("-n", "--count", type=int, default=5, help="quantos movimentos desenhar (padrão: 5)")
    ap.add_argument("--seed", type=int, default=1, help="seed do primeiro movimento (padrão: 1)")
    ap.add_argument("-o", "--output", type=pathlib.Path, default=pathlib.Path("mousenoise.svg"))
    ap.add_argument("--open", action="store_true", help="abre a imagem no navegador")
    args = ap.parse_args(argv)
    points = args.points or [(100.0, 300.0), (900.0, 250.0)]
    if len(points) < 2:
        ap.error("passe pelo menos dois pontos: partida e chegada")
    if args.count < 1:
        ap.error("--count deve ser pelo menos 1")
    try:
        profile = PROFILES[args.profile].with_(**dict(args.fields))
        paths = [generate_path_through(points, profile, args.seed + i, target_width=args.width,
                                       speed=args.speed, duration=args.duration) for i in range(args.count)]
    except (TypeError, ValueError) as error:
        ap.error(str(error))
    times = [path[-1].t for path in paths]
    title = f"{args.profile} · {args.count} movimento(s) · {min(times):.2f} a {max(times):.2f} s"
    args.output.write_text(draw(paths, points, title), encoding="utf-8")
    print(f"{args.output}: {min(times):.2f} a {max(times):.2f} s por movimento")
    if args.open:
        webbrowser.open(args.output.resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
