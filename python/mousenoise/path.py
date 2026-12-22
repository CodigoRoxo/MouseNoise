"""Geração da trajetória humanizada. Implementa SPEC.md §3 passo a passo."""

from __future__ import annotations

import math
import os
from dataclasses import fields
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


def _blend(first, second, min_gap: float):
    """Soma o 2º sub-movimento ao 1º no trecho em que se sobrepõem: vira curva, não quina."""
    aim = first[-1]
    out = []
    j = 0
    for p in first:
        if p.t <= second[0].t:
            out.append(p)
            continue
        while j < len(second) - 2 and second[j + 1].t < p.t:
            j += 1
        a, b = second[j], second[j + 1]
        k = (p.t - a.t) / (b.t - a.t)
        out.append(Point(p.x + (a.x + (b.x - a.x) * k - aim.x), p.y + (a.y + (b.y - a.y) * k - aim.y), p.t))
    out.extend(q for q in second[:-1] if q.t > aim.t + min_gap)
    out.append(second[-1])
    return out


def _validate_profile(p: Profile) -> None:
    for f in fields(p):
        if not math.isfinite(getattr(p, f.name)):
            raise ValueError(f"{f.name} deve ser um número finito, recebido {getattr(p, f.name)}")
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
    if not (0.0 <= p.undershoot_min <= p.undershoot_max < 1.0):
        raise ValueError("undershoot_min e undershoot_max devem estar em [0, 1), nessa ordem")
    if p.speed_straightness < 0.0:
        raise ValueError(f"speed_straightness não pode ser negativo, recebido {p.speed_straightness}")
    if not (0.0 <= p.end_spread <= 1.0):
        raise ValueError(f"end_spread deve estar em [0, 1], recebido {p.end_spread}")
    if min(p.click_pause_min, p.click_pause_max, p.click_hold_min, p.click_hold_max) < 0.0:
        raise ValueError("os tempos de clique não podem ser negativos")


def _shape_for_speed(p: Profile) -> Profile:
    """Rápido sai mais reto e limpo; devagar, com mais ondulação e tremor (SPEC §3.0)."""
    if p.speed == 1.0 or p.speed_straightness == 0.0:
        return p
    g = min(2.0, p.speed ** -p.speed_straightness)
    calm, slow = min(1.0, g), max(1.0, g)
    return p.with_(
        arc_strength=p.arc_strength * calm, hook_min_px=p.hook_min_px * calm, hook_max_px=p.hook_max_px * calm,
        wobble=p.wobble * g, wobble_max_px=p.wobble_max_px * g, wobble_frequency=p.wobble_frequency * slow,
        tremor_px=p.tremor_px * slow,
    )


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
    último ponto é sempre exatamente ``end`` (a não ser com ``end_spread`` > 0,
    que varia a chegada dentro de ``target_width``). Mesma ``seed`` + mesmo perfil =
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
    _validate_profile(p)
    p = _shape_for_speed(p)
    if seed is None:
        seed = int.from_bytes(os.urandom(8), "little")
    sx, sy = float(start[0]), float(start[1])
    ex, ey = float(end[0]), float(end[1])
    if not all(map(math.isfinite, (sx, sy, ex, ey))):
        raise ValueError(f"start e end devem ser finitos, recebido {(sx, sy)} -> {(ex, ey)}")
    dx, dy = ex - sx, ey - sy
    dist = math.hypot(dx, dy)
    if dist < 0.5:
        return [Point(ex, ey, 0.0)]
    rng = Rng(seed)

    if p.end_spread > 0.0:
        r = p.end_spread * p.target_width * 0.5
        ox = rng.uniform(-1.0, 1.0) + rng.uniform(-1.0, 1.0) + rng.uniform(-1.0, 1.0)
        oy = rng.uniform(-1.0, 1.0) + rng.uniform(-1.0, 1.0) + rng.uniform(-1.0, 1.0)
        ex += r * ox / 3.0
        ey += r * oy / 3.0
        dx, dy = ex - sx, ey - sy
        dist = math.hypot(dx, dy)
        if dist < 0.5:
            return [Point(ex, ey, 0.0)]
    ux, uy = dx / dist, dy / dist

    duration = p.fitts_a + p.fitts_b * math.log2(dist / p.target_width + 1.0)
    duration *= 1.0 + rng.uniform(-p.duration_jitter, p.duration_jitter)
    duration /= p.speed
    duration = min(p.max_duration, max(p.min_duration, duration))

    # Sub-movimento principal erra um pouco (passa ou para antes) e um curto corrige.
    amt = 0.0
    if dist >= p.overshoot_min_distance:
        if rng.chance(p.overshoot_chance):
            amt = rng.uniform(p.overshoot_min_px, p.overshoot_max_px)
        elif rng.chance(p.undershoot_chance):
            amt = -dist * rng.uniform(p.undershoot_min, p.undershoot_max)
    if amt != 0.0:
        w = 0.5 if amt > 0.0 else 0.25  # quem para antes erra mais na distância que na direção
        side = rng.uniform(-w, w) * amt
        aim = (ex + ux * amt - uy * side, ey + uy * amt + ux * side)
        pts = _segment((sx, sy), aim, duration * 0.85, rng, p, False, 1.0, 0.0)
        corr_dur = min(duration * 0.15 + 0.06 / p.speed, p.max_duration - duration * 0.85)
        lap = min(corr_dur, duration * 0.85) * 0.5  # a correção começa antes de o 1º terminar
        corr = _segment(aim, (ex, ey), corr_dur + lap, rng, p, True, 0.3, pts[-1].t - lap)
        pts = _blend(pts, corr, 0.5 / p.sample_rate)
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


class Tracker:
    """Rastreador em malha fechada para alvos em movimento (SPEC.md §3.3).

    Preserva a velocidade instantânea ``(vx, vy)`` quando o alvo muda de posição
    no meio do trajeto e projeta o ponto futuro do alvo pela velocidade estimada
    ``(vgx, vgy)``, mantendo arco orgânico, wobble (Perlin 1D), tremor e
    escalonamento temporal pela Lei de Fitts.
    """

    def __init__(
        self,
        start: Sequence[float] = (0.0, 0.0),
        profile: "Profile | str | None" = None,
        seed: Optional[int] = None,
        *,
        target_width: Optional[float] = None,
        speed: Optional[float] = None,
        lead: float = 1.0,
        initial_velocity: Sequence[float] = (0.0, 0.0),
    ):
        p = get_profile(profile)
        if target_width is not None:
            p = p.with_(target_width=max(1.0, float(target_width)))
        if speed is not None:
            p = p.with_(speed=float(speed))
        _validate_profile(p)
        if seed is None:
            seed = int.from_bytes(os.urandom(8), "little")

        self.profile = p
        self.lead = float(lead)
        self.x = float(start[0])
        self.y = float(start[1])
        self.vx = float(initial_velocity[0])
        self.vy = float(initial_velocity[1])
        self.gx = self.x
        self.gy = self.y
        self.vgx = 0.0
        self.vgy = 0.0
        self.t = 0.0
        self.has_target = False
        self._dx_drift = 0.0
        self._dy_drift = 0.0
        self._rx = lround(self.x)
        self._ry = lround(self.y)

        rng = Rng(seed)
        self._n_wob = Noise1D(rng)
        self._n_tx = Noise1D(rng)
        self._n_ty = Noise1D(rng)
        arc_s = rng.sign()
        arc_m = rng.uniform(0.4, 1.0)
        self._arc_bias = arc_s * p.arc_strength * arc_m
        ov_u = rng.uniform(0.4, 1.0)
        self._zeta = 1.0 - 0.75 * p.overshoot_chance * ov_u
        hook_s = rng.sign()
        hook_m = rng.uniform(p.hook_min_px, p.hook_max_px) * p.hook_chance
        self._hook_px = hook_s * hook_m

    def _wn(self, dist: float) -> float:
        p = self.profile
        tf = p.fitts_a + p.fitts_b * math.log2(dist / p.target_width + 1.0)
        tf = min(p.max_duration, max(p.min_duration, tf / p.speed))
        return 5.8 / tf

    def predicted_target(self) -> tuple[float, float]:
        """Ponto futuro estimado ``(aim_x, aim_y)`` para onde o cursor aponta."""
        dist = math.hypot(self.gx - self.x, self.gy - self.y)
        wn = self._wn(dist)
        lead_t = min(0.35, max(0.0, self.lead * (2.0 * self._zeta / wn)))
        return (self.gx + self.vgx * lead_t, self.gy + self.vgy * lead_t)

    def step(
        self,
        target: Sequence[float],
        dt: Optional[float] = None,
        drift: Sequence[float] = (0.0, 0.0),
    ) -> Point:
        """Avança ``dt`` segundos em direção a ``target`` preservando o movimento.

        ``drift``: velocidade adicional contínua ``(vx_drift, vy_drift)`` em px/s
        (ex.: ``(0, 140)`` para arraste contínuo para baixo somado ao movimento até o alvo
        no mesmo acumulador sub-pixel).
        """
        p = self.profile
        tx, ty = float(target[0]), float(target[1])
        dt_val = (1.0 / p.sample_rate) if (dt is None or dt <= 0.0) else float(dt)
        self._dx_drift += float(drift[0]) * dt_val
        self._dy_drift += float(drift[1]) * dt_val

        if not self.has_target:
            self.gx, self.gy = tx, ty
            self.has_target = True
        else:
            shift = math.hypot(tx - self.gx, ty - self.gy)
            # Filtro anti-flickering: amortece micro-oscilações (< 3 px) do detector
            blend = (shift / 3.0) * (shift / 3.0) if shift < 3.0 else 1.0
            eff_tx = self.gx + (tx - self.gx) * blend
            eff_ty = self.gy + (ty - self.gy) * blend
            raw_vx = (eff_tx - self.gx) / dt_val
            raw_vy = (eff_ty - self.gy) / dt_val
            raw_spd = math.hypot(raw_vx, raw_vy)
            max_v = 2500.0 * p.speed
            if raw_spd > max_v:
                scale = max_v / raw_spd
                raw_vx *= scale
                raw_vy *= scale
            alpha = dt_val / (0.04 + dt_val)
            self.vgx += alpha * (raw_vx - self.vgx)
            self.vgy += alpha * (raw_vy - self.vgy)
            self.gx, self.gy = eff_tx, eff_ty

        k = max(1, int(math.ceil(dt_val * p.sample_rate - 1e-9)))
        h = dt_val / k
        zeta = self._zeta

        for _ in range(k):
            self.t += h
            dx = self.gx - self.x
            dy = self.gy - self.y
            dist = math.hypot(dx, dy)
            wn = self._wn(dist)
            lead_t = min(0.35, max(0.0, self.lead * (2.0 * zeta / wn)))

            spd = math.hypot(self.vx, self.vy)
            if spd > 1.0:
                ux, uy = self.vx / spd, self.vy / spd
            elif dist > 1e-6:
                ux, uy = dx / dist, dy / dist
            else:
                ux, uy = 1.0, 0.0
            px, py = -uy, ux

            q = min(1.0, dist / (p.target_width * 3.0))
            hook_off = self._hook_px * 4.0 * q * (1.0 - q)
            aim_x = self.gx + self.vgx * lead_t + px * hook_off
            aim_y = self.gy + self.vgy * lead_t + py * hook_off

            wn_damp = wn * (1.0 - 0.50 * p.overshoot_chance * (1.0 - q))
            ax = (wn * wn) * (aim_x - self.x) - 2.0 * zeta * wn_damp * self.vx
            ay = (wn * wn) * (aim_y - self.y) - 2.0 * zeta * wn_damp * self.vy

            wf = p.wobble_frequency
            lat = wn * spd * q * (
                self._arc_bias + p.wobble * 3.0 * self._n_wob(self.t * wf)
            )
            lon = wn * spd * q * (p.wobble * 1.5 * self._n_tx(self.t * wf + 17.0))
            self.vx += (ax + px * lat + ux * lon) * h
            self.vy += (ay + py * lat + uy * lon) * h
            self.x += self.vx * h
            self.y += self.vy * h

        spd = math.hypot(self.vx, self.vy)
        dist = math.hypot(self.gx - self.x, self.gy - self.y)
        v_targ = math.hypot(self.vgx, self.vgy)
        drift_spd = math.hypot(float(drift[0]), float(drift[1]))
        if dist < 0.5 and spd < 5.0 and v_targ < 5.0 and drift_spd == 0.0:
            self.x, self.y = self.gx, self.gy
            self.vx, self.vy = 0.0, 0.0
            return Point(self.gx + self._dx_drift, self.gy + self._dy_drift, self.t)

        # Fade suave do tremor perto do alvo para evitar flickering de +-1 px na parada
        dist_fade = min(1.0, dist / max(1.0, p.target_width * 0.5))
        act = min(1.0, (spd * dist_fade + drift_spd * 0.5) / 80.0)
        tf_trem = p.tremor_px * act

        drift_ox, drift_oy = self._dx_drift, self._dy_drift
        ddist = math.hypot(drift_ox, drift_oy)
        if ddist > 1e-6 and drift_spd > 0.0:
            dux, duy = float(drift[0]) / drift_spd, float(drift[1]) / drift_spd
            dpx, dpy = -duy, dux
            ramp = min(1.0, ddist / 30.0)
            wf = p.wobble_frequency
            lat_off = ramp * p.wobble * 220.0 * self._n_wob(self.t * wf * 1.2)
            lon_off = ramp * p.wobble * 110.0 * self._n_tx(self.t * wf + 17.0)
            drift_ox += dpx * lat_off + dux * lon_off
            drift_oy += dpy * lat_off + duy * lon_off

        return Point(
            self.x + drift_ox + tf_trem * self._n_tx(self.t * 12.0),
            self.y + drift_oy + tf_trem * self._n_ty(self.t * 12.0),
            self.t,
        )

    def step_delta(
        self,
        target: Sequence[float],
        dt: Optional[float] = None,
        drift: Sequence[float] = (0.0, 0.0),
    ) -> tuple[int, int, float]:
        """Avança ``dt`` segundos e retorna o delta inteiro ``(dx, dy, t)`` acumulando sub-pixels."""
        pt = self.step(target, dt, drift=drift)
        nx, ny = lround(pt.x), lround(pt.y)
        dx, dy = nx - self._rx, ny - self._ry
        self._rx, self._ry = nx, ny
        return (dx, dy, pt.t)

    def step_by(
        self,
        offset: Sequence[float],
        dt: Optional[float] = None,
        drift: Sequence[float] = (0.0, 0.0),
    ) -> tuple[int, int, float]:
        """Avança ``dt`` segundos usando o deslocamento ``(ox, oy)`` do alvo relativo ao cursor."""
        return self.step_delta((self.x + float(offset[0]), self.y + float(offset[1])), dt, drift=drift)

    def settled(self, tol_px: float = 1.0, tol_vel: float = 15.0) -> bool:
        """Retorna ``True`` quando o cursor alcançou o alvo e ambos estabilizaram."""
        return (
            self.has_target
            and math.hypot(self.gx - self.x, self.gy - self.y) <= tol_px
            and math.hypot(self.vx, self.vy) <= tol_vel
            and math.hypot(self.vgx, self.vgy) <= tol_vel
        )


class HandMonitor:
    """Mede a velocidade instantânea e o ritmo médio (``speed``) do mouse do usuário.

    Permite iniciar o :class:`Tracker` com a mesma velocidade e ritmo em que a mão
    do usuário já estava se movendo antes da ativação.
    """

    def __init__(self, reference_px_per_sec: float = 1200.0):
        self.reference_px_per_sec = max(1.0, float(reference_px_per_sec))
        self.vx = 0.0
        self.vy = 0.0
        self.avg_speed_px = self.reference_px_per_sec
        self._last_pos: Optional[tuple[float, float]] = None

    def observe_delta(self, dx: float, dy: float, dt: float) -> None:
        """Registra um deslocamento ``(dx, dy)`` ocorrido em ``dt`` segundos."""
        if dt <= 0.0:
            return
        inst_vx = float(dx) / dt
        inst_vy = float(dy) / dt
        alpha = dt / (0.03 + dt)
        self.vx += alpha * (inst_vx - self.vx)
        self.vy += alpha * (inst_vy - self.vy)
        spd = math.hypot(self.vx, self.vy)
        if spd > 80.0:
            self.avg_speed_px += 0.15 * (spd - self.avg_speed_px)

    def observe_position(self, pos: Sequence[float], dt: float) -> None:
        """Registra a posição atual ``(x, y)`` após ``dt`` segundos."""
        px, py = float(pos[0]), float(pos[1])
        if self._last_pos is not None:
            self.observe_delta(px - self._last_pos[0], py - self._last_pos[1], dt)
        self._last_pos = (px, py)

    def velocity(self) -> tuple[float, float]:
        """Velocidade instantânea filtrada ``(vx, vy)`` para passar em ``initial_velocity``."""
        return (self.vx, self.vy)

    def speed_multiplier(self, min_speed: float = 0.5, max_speed: float = 3.0) -> float:
        """Multiplicador ``speed`` estimado para igualar a velocidade do usuário."""
        return min(max_speed, max(min_speed, self.avg_speed_px / self.reference_px_per_sec))
