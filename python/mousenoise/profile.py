"""Perfis de movimento: todos os "botões" da humanização. Campos = SPEC.md §2."""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Profile:
    # Tempo — Lei de Fitts: T = a + b * log2(D / W + 1)
    fitts_a: float = 0.10
    fitts_b: float = 0.11
    target_width: float = 20.0
    duration_jitter: float = 0.15
    min_duration: float = 0.08
    max_duration: float = 2.5
    sample_rate: float = 125.0
    timing_jitter: float = 0.15
    speed: float = 1.0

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
    overshoot_chance: float = 0.30
    overshoot_min_px: float = 4.0
    overshoot_max_px: float = 14.0
    overshoot_min_distance: float = 120.0
    hook_chance: float = 0.65
    hook_min_px: float = 2.0
    hook_max_px: float = 9.0
    hook_fraction: float = 0.14
    settle_time: float = 0.0

    def with_(self, **changes) -> "Profile":
        """Cópia com alterações: ``PROFILES['natural'].with_(tremor_px=0)``."""
        return replace(self, **changes)


PROFILES: dict[str, Profile] = {
    "natural": Profile(),
    "precise": Profile(
        fitts_b=0.14, arc_strength=0.06, wobble=0.012, tremor_px=0.3,
        overshoot_chance=0.12, overshoot_min_px=2.0, overshoot_max_px=6.0,
        hook_chance=0.35, hook_min_px=1.0, hook_max_px=4.0,
    ),
    "fast": Profile(
        fitts_a=0.05, fitts_b=0.07, arc_strength=0.16, wobble=0.03, peak_velocity_at=0.38,
        overshoot_chance=0.5, overshoot_min_px=8.0, overshoot_max_px=25.0,
        hook_chance=0.8, hook_min_px=3.0, hook_max_px=12.0,
    ),
    "lazy": Profile(
        fitts_a=0.2, fitts_b=0.16, arc_strength=0.18, wobble=0.04, tremor_px=0.9,
        overshoot_chance=0.2, hook_chance=0.7, settle_time=0.08,
    ),
    "robotic": Profile(
        duration_jitter=0.0, timing_jitter=0.0, arc_strength=0.0, wobble=0.0, tremor_px=0.0,
        peak_velocity_at=0.5, overshoot_chance=0.0, hook_chance=0.0,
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
