"""Geração da trajetória humanizada. Implementa SPEC.md §3 passo a passo."""

from __future__ import annotations

import math
import os
from typing import NamedTuple, Optional, Sequence

from .noise import Noise1D, Rng
from .profile import Profile, get_profile


class Point(NamedTuple):
    x: float
    y: float
    t: float  # segundos desde o início do movimento


def _min_jerk(w: float) -> float:
    return w * w * w * (10.0 + w * (-15.0 + 6.0 * w))


def _segment(a, b, dur, rng: Rng, p: Profile, allow_hook: bool, scale: float, t0: float):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    dist = math.hypot(dx, dy)
    if dist < 0.5:
        return [Point(ax, ay, t0), Point(bx, by, t0 + dur)]
    ux, uy = dx / dist, dy / dist
    px, py = -uy, ux

    # 3.1 Arco principal (Bézier cúbica)
    sgn = rng.sign()
    sgn2 = sgn if rng.chance(p.arc_same_side) else -sgn
    arc = p.arc_strength * dist * scale
    off1 = sgn * arc * rng.uniform(0.3, 1.0)
    off2 = sgn2 * arc * rng.uniform(0.3, 1.0)
    k1 = rng.uniform(0.2, 0.4)
    k2 = rng.uniform(0.6, 0.8)
    c1x, c1y = ax + dx * k1 + px * off1, ay + dy * k1 + py * off1
    c2x, c2y = ax + dx * k2 + px * off2, ay + dy * k2 + py * off2

    # 3.2 Geradores de ruído (ordem fixa!)
    n_wob = Noise1D(rng)
    n_tx = Noise1D(rng)
    n_ty = Noise1D(rng)
    wob = min(p.wobble * dist, p.wobble_max_px) * scale

    # 3.3 Curvinha final
    hook = 0.0
    if allow_hook and rng.chance(p.hook_chance):
        hook = rng.sign() * rng.uniform(p.hook_min_px, p.hook_max_px) * min(1.0, dist / 150.0)

    # 3.4 Instantes de amostragem com jitter
    n = max(2, math.ceil(dur * p.sample_rate))
    dt = 1.0 / p.sample_rate
    ts = [0.0]
    acc = 0.0
    for _ in range(n):
        acc += dt * (1.0 + rng.uniform(-p.timing_jitter, p.timing_jitter))
        ts.append(acc)
    k = dur / acc
    ts = [t * k for t in ts]

    peak = min(0.95, max(0.05, p.peak_velocity_at))
    expo = math.log(0.5) / math.log(peak)
    hf = p.hook_fraction

    out = []
    for i, t in enumerate(ts):
        if i == 0:
            out.append(Point(ax, ay, t0))
            continue
        if i == n:
            out.append(Point(bx, by, t0 + dur))
            break
        tau = t / dur
        s = _min_jerk(tau ** expo)
        m = 1.0 - s
        bez_x = m * m * m * ax + 3 * m * m * s * c1x + 3 * m * s * s * c2x + s * s * s * bx
        bez_y = m * m * m * ay + 3 * m * m * s * c1y + 3 * m * s * s * c2y + s * s * s * by
        off = wob * math.sin(math.pi * s) * n_wob(s * p.wobble_frequency)
        if hook != 0.0 and s > 1.0 - hf:
            q = (s - (1.0 - hf)) / hf
            off += hook * 4.0 * q * (1.0 - q)
        tf = p.tremor_px * (1.0 - s ** 8)
        x = bez_x + px * off + tf * n_tx(t * 12.0)
        y = bez_y + py * off + tf * n_ty(t * 12.0)
        out.append(Point(x, y, t0 + t))
    return out


def generate_path(
    start: Sequence[float],
    end: Sequence[float],
    profile: "Profile | str | None" = None,
    seed: Optional[int] = None,
    *,
    target_width: Optional[float] = None,
    speed: Optional[float] = None,
) -> list[Point]:
    """Gera uma trajetória humanizada de ``start`` até ``end``.

    Retorna uma lista de :class:`Point` ``(x, y, t)`` em coordenadas float. O
    último ponto é sempre exatamente ``end``. Mesma ``seed`` + mesmo perfil =
    mesma trajetória em qualquer linguagem suportada.

    ``target_width``: tamanho do elemento-alvo em px (alvos menores => movimento
    mais lento e cuidadoso, pela Lei de Fitts). ``speed``: multiplicador de
    velocidade (2.0 = metade do tempo). Ambos sobrescrevem o perfil.
    """
    p = get_profile(profile)
    if target_width is not None:
        p = p.with_(target_width=max(1.0, float(target_width)))
    if speed is not None:
        p = p.with_(speed=float(speed))
    if p.speed <= 0.0:
        raise ValueError(f"speed deve ser > 0, recebido {p.speed}")
    if p.sample_rate <= 0.0:
        raise ValueError(f"sample_rate deve ser > 0, recebido {p.sample_rate}")
    if p.target_width <= 0.0:
        raise ValueError(f"target_width deve ser > 0, recebido {p.target_width}")
    if p.min_duration <= 0.0 or p.max_duration < p.min_duration:
        raise ValueError("min_duration deve ser > 0 e <= max_duration")
    if not (0.0 <= p.timing_jitter < 1.0):
        raise ValueError(f"timing_jitter deve estar em [0, 1), recebido {p.timing_jitter}")
    if seed is None:
        seed = int.from_bytes(os.urandom(8), "little")
    sx, sy = float(start[0]), float(start[1])
    ex, ey = float(end[0]), float(end[1])
    dx, dy = ex - sx, ey - sy
    dist = math.hypot(dx, dy)
    if dist < 0.5:
        return [Point(ex, ey, 0.0)]
    ux, uy = dx / dist, dy / dist
    rng = Rng(seed)

    duration = p.fitts_a + p.fitts_b * math.log2(dist / p.target_width + 1.0)
    duration *= 1.0 + rng.uniform(-p.duration_jitter, p.duration_jitter)
    duration /= p.speed
    duration = min(p.max_duration, max(p.min_duration, duration))

    if dist >= p.overshoot_min_distance and rng.chance(p.overshoot_chance):
        amt = rng.uniform(p.overshoot_min_px, p.overshoot_max_px)
        side = rng.uniform(-0.5, 0.5) * amt
        aim = (ex + ux * amt - uy * side, ey + uy * amt + ux * side)
        pts = _segment((sx, sy), aim, duration * 0.85, rng, p, False, 1.0, 0.0)
        corr = _segment(aim, (ex, ey), duration * 0.15 + 0.06, rng, p, True, 0.3, pts[-1].t)
        pts.extend(corr[1:])
    else:
        pts = _segment((sx, sy), (ex, ey), duration, rng, p, True, 1.0, 0.0)

    if p.settle_time > 0.0:
        n_x = Noise1D(rng)
        n_y = Noise1D(rng)
        steps = math.ceil(p.settle_time * p.sample_rate)
        t_end = pts[-1].t
        for i in range(1, steps + 1):
            t = t_end + i / p.sample_rate
            pts.append(Point(ex + p.tremor_px * n_x(t * 12.0), ey + p.tremor_px * n_y(t * 12.0), t))
        pts.append(Point(ex, ey, t_end + (steps + 1) / p.sample_rate))
    return pts


def lround(v: float) -> int:
    """Arredonda metade para longe do zero (igual a std::lround), não "para o par"."""
    frac, whole = math.modf(v)
    if v >= 0.0:
        return int(whole) + (1 if frac >= 0.5 else 0)
    return int(whole) - (1 if frac <= -0.5 else 0)


def to_deltas(path: Sequence[Point]) -> list[tuple[int, int, float]]:
    """Converte a trajetória em movimentos RELATIVOS inteiros ``(dx, dy, t)``.

    Para jogos/apps com raw input, RDP, VMs e qualquer API que só aceite
    deslocamento. O erro de arredondamento é acumulado, então a soma dos deltas
    leva exatamente ao destino (arredondado). Deltas (0, 0) são omitidos.
    """
    out = []
    if not path:
        return out
    cx, cy = lround(path[0].x), lround(path[0].y)
    for p in path[1:]:
        nx, ny = lround(p.x), lround(p.y)
        if nx != cx or ny != cy:
            out.append((nx - cx, ny - cy, p.t))
            cx, cy = nx, ny
    return out
