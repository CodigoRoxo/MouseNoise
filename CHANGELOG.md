# Changelog

## [Unreleased]

### Adicionado
- **`Tracker` para alvos em movimento (Python e C++17, SPEC §3.3)**: controlador em malha fechada que preserva o vetor velocidade instantânea `(vx, vy)` quando o alvo muda de posição e projeta o ponto futuro `(aim_x, aim_y)` a partir da velocidade estimada `(vgx, vgy)` do alvo, mantendo Lei de Fitts, arco natural, wobble (Perlin 1D), tremor e determinismo por seed entre linguagens.
- **Modos absoluto, delta e offset relativo ao cursor no `Tracker`**: `step()`, `step_delta()`, `step_by()`, `predicted_target()` e `settled()`, além dos atalhos de alto nível `Mouse.tracker()`, `Mouse.follow()` e `Mouse.follow_by()` em Python e C++.
- **Visualização `docs/tracking.svg`**: gerada via `python/examples/visualize.py`.

### Corrigido
- **Paridade de `speed` em `Mouse` (Python/C++)**: `Mouse` em Python agora multiplica o `speed` informado por `profile.speed`, igual ao `Mouse::tuned` em C++.
- **Seed inicial em `Mouse` (Python)**: `Mouse(seed=N)` agora utiliza `N` no primeiro movimento antes de incrementar (corrige off-by-one).
- **Arredondamento IEEE-754 em `lround` (Python)**: substituído `floor(v + 0.5)` por `math.modf(v)` para evitar double-rounding em casos de borda como `nextafter(0.5, 0.0)` e manter paridade exata com `std::lround`.
- **Validação de parâmetros em `generate_path` (Python/C++)**: rejeita `speed <= 0`, `sample_rate <= 0`, `target_width <= 0`, `min_duration <= 0`, `max_duration < min_duration` e `timing_jitter` fora de `[0, 1)`.
- **Paridade no `dump_path.cpp`**: aplica `(std::max)(1.0, w)` em `target_width` recebido via CLI.
- **Proteção contra macros do Windows (`mousenoise.hpp`)**: chamadas `std::min`/`std::max` protegidas com parênteses contra poluição de macros `min`/`max` quando `<windows.h>` é incluído antes.
- **`Win32Backend` e `CallbackBackend` (Python)**: definidos `argtypes`/`restype` no `ctypes`, uso de `POINT` local em `position()` e atualização de posição interna em `CallbackBackend.move_relative()`.
- **Build e empacotamento**: `CMakeLists.txt` compatível com CMake 3.14+ (sem depender de `PROJECT_IS_TOP_LEVEL` do CMake 3.21) e `pyproject.toml` com `license = {text = "MIT"}` compatível com `setuptools>=68`.

### Testes
- Adicionados testes em `tests/test_path.py` para casos de borda do `lround`, `Mouse` (`seed` e multiplicação de `speed`), `CallbackBackend.move_relative` e validação de parâmetros inválidos.
