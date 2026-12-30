"""Perfis de movimento: todos os "botões" da humanização. Campos = SPEC.md §2."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace


@dataclass(frozen=True)
class Profile:
    # Tempo — Lei de Fitts: T = a + b * log2(D / W + 1)
    fitts_a: float = 0.10
    fitts_b: float = 0.18
    target_width: float = 20.0
    duration_jitter: float = 0.15
    min_duration: float = 0.08
    max_duration: float = 2.5
    sample_rate: float = 125.0
    timing_jitter: float = 0.15
    speed: float = 1.0
    speed_straightness: float = 0.7  # quanto a velocidade endireita o caminho (0 = só muda o tempo)
    duration: float = 0.0  # > 0 = tempo total fixo (s), no lugar da Lei de Fitts e de `speed`

    # Forma
    arc_strength: float = 0.12
    arc_same_side: float = 0.8
    wobble: float = 0.025
    wobble_max_px: float = 18.0
    wobble_frequency: float = 2.5
    tremor_px: float = 0.6

    # Velocidade
    peak_velocity_at: float = 0.42

    # Chegada
    overshoot_chance: float = 0.15
    overshoot_min_px: float = 4.0
    overshoot_max_px: float = 14.0
    overshoot_min_distance: float = 120.0  # vale também para o undershoot
    undershoot_chance: float = 0.40  # parar um pouco antes do alvo e completar
    undershoot_min: float = 0.02  # fração da distância que falta
    undershoot_max: float = 0.08
    hook_chance: float = 0.65
    hook_min_px: float = 2.0
    hook_max_px: float = 9.0
    hook_fraction: float = 0.14
    settle_time: float = 0.0
    end_spread: float = 0.0  # 0 = termina exato no ponto; 1 = espalha por todo o target_width

    # Clique (s): espera entre chegar e apertar, e tempo com o botão apertado
    click_pause_min: float = 0.04
    click_pause_max: float = 0.14
    click_hold_min: float = 0.06
    click_hold_max: float = 0.13
    click_gap_min: float = 0.05  # entre os cliques de um clique duplo ou triplo
    click_gap_max: float = 0.12

    # Rolagem: toques em sequências curtas, com pausa para o dedo voltar
    scroll_step: float = 120.0  # tamanho de um toque (120 = um "clique" da rodinha)
    scroll_tick: float = 0.045  # s entre toques da mesma sequência
    scroll_burst: float = 5.0  # toques por sequência
    scroll_pause: float = 0.22  # s entre sequências
    scroll_jitter: float = 0.35  # variação dos três de cima

    def with_(self, **changes) -> "Profile":
        """Cópia com alterações: ``PROFILES['natural'].with_(tremor_px=0)``."""
        names = [f.name for f in fields(self)]
        unknown = [k for k in changes if k not in names]
        if unknown:
            raise TypeError(f"Campo de perfil desconhecido: {', '.join(unknown)}. Opções: {', '.join(names)}")
        return replace(self, **changes)


PROFILES: dict[str, Profile] = {
    "natural": Profile(),
    "precise": Profile(
        fitts_a=0.12, fitts_b=0.23, arc_strength=0.06, wobble=0.012, tremor_px=0.3,
        overshoot_chance=0.05, overshoot_min_px=2.0, overshoot_max_px=6.0,
        undershoot_chance=0.45, undershoot_max=0.05,
        hook_chance=0.35, hook_min_px=1.0, hook_max_px=4.0,
        click_pause_min=0.08, click_pause_max=0.22, click_gap_min=0.07, click_gap_max=0.14,
        scroll_tick=0.07, scroll_burst=3.0, scroll_pause=0.3,
    ),
    "fast": Profile(
        fitts_a=0.05, fitts_b=0.14, arc_strength=0.07, wobble=0.015, peak_velocity_at=0.38,
        overshoot_chance=0.4, overshoot_min_px=5.0, overshoot_max_px=16.0, undershoot_chance=0.2,
        hook_chance=0.5, hook_min_px=2.0, hook_max_px=6.0,
        click_pause_min=0.01, click_pause_max=0.06, click_hold_min=0.05, click_hold_max=0.09,
        click_gap_min=0.03, click_gap_max=0.07, scroll_tick=0.025, scroll_burst=8.0, scroll_pause=0.15,
    ),
    "lazy": Profile(
        fitts_a=0.25, fitts_b=0.24, arc_strength=0.18, wobble=0.04, tremor_px=0.9,
        overshoot_chance=0.1, undershoot_chance=0.35, hook_chance=0.7, settle_time=0.08,
        click_pause_min=0.1, click_pause_max=0.3, click_hold_min=0.08, click_hold_max=0.17,
        click_gap_min=0.08, click_gap_max=0.16, scroll_tick=0.06, scroll_burst=4.0, scroll_pause=0.35,
    ),
    "robotic": Profile(
        duration_jitter=0.0, timing_jitter=0.0, arc_strength=0.0, wobble=0.0, tremor_px=0.0,
        peak_velocity_at=0.5, overshoot_chance=0.0, undershoot_chance=0.0, hook_chance=0.0,
        click_pause_min=0.0, click_pause_max=0.0, click_hold_min=0.07, click_hold_max=0.07,
        click_gap_min=0.07, click_gap_max=0.07, scroll_jitter=0.0,
    ),
}


def get_profile(profile: "Profile | str | None") -> Profile:
    if profile is None:
        return PROFILES["natural"]
    if isinstance(profile, Profile):
        return profile
    try:
        return PROFILES[profile]
    except KeyError:
        raise ValueError(f"Perfil desconhecido {profile!r}. Opções: {sorted(PROFILES)}") from None
