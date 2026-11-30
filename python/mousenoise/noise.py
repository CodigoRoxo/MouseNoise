"""PRNG portável (SplitMix64) e Perlin noise 1D.

Tudo aqui é implementado à mão (sem ``random``) para que qualquer linguagem
reproduza exatamente a mesma sequência a partir da mesma seed. Ver SPEC.md.
"""

from __future__ import annotations

import math

_MASK = 0xFFFFFFFFFFFFFFFF


class Rng:
    """SplitMix64. Idêntico em todas as implementações do MouseNoise."""

    def __init__(self, seed: int):
        self.state = seed & _MASK

    def next_u64(self) -> int:
        self.state = (self.state + 0x9E3779B97F4A7C15) & _MASK
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK
        return z ^ (z >> 31)

    def uniform(self, a: float = 0.0, b: float = 1.0) -> float:
        return a + (b - a) * ((self.next_u64() >> 11) * (1.0 / 9007199254740992.0))

    def chance(self, p: float) -> bool:
        return self.uniform() < p

    def sign(self) -> float:
        return -1.0 if self.uniform() < 0.5 else 1.0

    def below(self, n: int) -> int:
        return self.next_u64() % n


def _fade(t: float) -> float:
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


class Noise1D:
    """Perlin noise 1D fractal (3 oitavas). Saída em [-1, 1].

    Valores de ``x`` próximos produzem saídas próximas — é isso que torna o
    desvio orgânico em vez de "chiado" aleatório.
    """

    OCTAVES = 3

    def __init__(self, rng: Rng):
        self.grad = [rng.uniform(-1.0, 1.0) for _ in range(256)]
        perm = list(range(256))
        for i in range(255, 0, -1):
            j = rng.below(i + 1)
            perm[i], perm[j] = perm[j], perm[i]
        self.perm = perm + perm
        self.offset = rng.uniform(0.0, 1000.0)

    def _single(self, x: float) -> float:
        fl = math.floor(x)
        f = x - fl
        i0 = int(fl) & 255
        g0 = self.grad[self.perm[i0]]
        g1 = self.grad[self.perm[i0 + 1]]
        n0 = g0 * f
        n1 = g1 * (f - 1.0)
        return 2.0 * (n0 + _fade(f) * (n1 - n0))

    def __call__(self, x: float) -> float:
        x += self.offset
        total, amp, freq, norm = 0.0, 1.0, 1.0, 0.0
        for _ in range(self.OCTAVES):
            total += self._single(x * freq) * amp
            norm += amp
            amp *= 0.5
            freq *= 2.0
        return max(-1.0, min(1.0, total / norm))
