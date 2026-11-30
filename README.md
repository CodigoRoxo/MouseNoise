# 🖱️ MouseNoise

**Movimento de mouse humanizado, com a mesma lógica em várias linguagens.**

Você diz **onde** o mouse tem que chegar e o MouseNoise cuida do **como**: em vez de teleportar ou andar em linha reta, ele gera trajetórias como as de uma mão de verdade.

![preview](docs/preview.svg)

- **Arco natural** (Bézier cúbica)
- **Velocidade em sino** (minimum-jerk): acelera rápido e freia devagar
- **Duração pela Lei de Fitts**: distâncias maiores e alvos menores levam mais tempo
- **Ruído orgânico** (Perlin noise), **tremor da mão** e **jitter de tempo**
- **Overshoot**: às vezes passa do alvo e volta corrigindo
- **A curvinha no final**: a virada leve pra cima ou pra baixo ao chegar
- **Modo absoluto ou relativo**: `SetCursorPos` ou deltas (raw input, RDP, VMs)
- **Determinístico por seed**: mesma seed ⇒ mesma trajetória, **em qualquer linguagem**
- **Zero dependências**

| Linguagem | Onde |
|---|---|
| Python ≥ 3.8 | [`python/`](python/) |
| C++17 header-only | [`cpp/include/mousenoise/mousenoise.hpp`](cpp/include/mousenoise/mousenoise.hpp) |

<details>
<summary><b>📸 Veja cada recurso em ação</b></summary>

![nunca igual](docs/variety.svg)
![curvinha no final](docs/hook.svg)
![overshoot](docs/overshoot.svg)
![alvo em movimento](docs/tracking.svg)
![perfil de velocidade](docs/velocity.svg)

</details>

## Instalação

```bash
pip install "git+https://github.com/CodigoRoxo/MouseNoise.git#subdirectory=python"
```

C++: copie o `mousenoise.hpp` ou use CMake:
```cmake
add_subdirectory(MouseNoise/cpp)
target_link_libraries(seu_app PRIVATE mousenoise::mousenoise)
```

## Uso rápido

```python
from mousenoise import Mouse
mouse = Mouse(profile="natural")
mouse.move_to(800, 400)
mouse.click(300, 300)
mouse.drag_to(1200, 420)
```
```cpp
#include <mousenoise/mousenoise.hpp>
mousenoise::Mouse mouse(mousenoise::profiles::natural());   // Windows
mouse.move_to(800, 400);
mouse.drag_to(1200, 420);
```

## Mover até um elemento encontrado na tela

```python
x, y, w, h = localizar_elemento()                  # sua detecção (bounding box)
mouse.move_to(x + w / 2, y + h / 2, target_width=min(w, h))
```

| Parâmetro | Efeito |
|---|---|
| `target_width` | Tamanho do alvo em px. Alvos menores levam mais tempo (Lei de Fitts). |
| `speed` | Multiplicador: `2.0` leva metade do tempo, `0.5` o dobro. |
| `profile` | Estilo geral (ver [Perfis](#perfis)). |

A distância já entra no cálculo: movimentos longos demoram mais, têm arco maior e são os únicos que fazem overshoot.

**Posição relativa ao cursor** (ex.: a partir do centro de uma região de captura):
```python
mouse.move_by(alvo_x - centro_x, alvo_y - centro_y, target_width=10)
```

**Modo relativo (raw input).** Jogos 3D, RDP e VMs ignoram `SetCursorPos`. Use `relative=True`: a trajetória vira deltas inteiros cuja soma chega exatamente ao destino.
```python
mouse = Mouse(profile="natural", relative=True)
```
```cpp
mousenoise::Mouse mouse(mousenoise::profiles::natural(), /*relative=*/true);
```
> Quanto cada delta anda na tela depende do aplicativo (sensibilidade, DPI, aceleração do Windows).

## Alvo em movimento (preservação de velocidade + ponto futuro)

Quando o alvo se mexe enquanto o botão continua pressionado, use `Tracker` (passo a passo) ou `mouse.follow` / `mouse.follow_by`: em vez de parar e recomeçar do zero, o cursor **preserva o vetor velocidade atual** e aponta para o **ponto futuro estimado** da nova posição do alvo.

```python
from mousenoise import Tracker

tracker = Tracker(start=(100, 300), profile="natural", target_width=24)
while botao_pressionado():
    alvo_x, alvo_y = detectar_alvo()
    pt = tracker.step((alvo_x, alvo_y))          # ou tracker.step_delta(...) / tracker.step_by((dx, dy))
    mover_cursor(pt.x, pt.y)
```

Ou direto pela classe `Mouse`:
```python
# Coordenadas absolutas na tela (retorne None quando soltar o botão)
mouse.follow(lambda: detectar_alvo() if botao_pressionado() else None, target_width=24)

# Deslocamento (dx, dy) relativo ao cursor (ex.: centro do FOV + relative=True)
mouse.follow_by(lambda: detectar_offset_fov() if botao_pressionado() else None, target_width=24)
```
```cpp
mousenoise::Tracker tracker({100, 300}, mousenoise::profiles::natural(), /*seed=*/42);
auto pt = tracker.step({alvo_x, alvo_y});        // ou tracker.step_delta(...) / tracker.step_by({dx, dy})
```

## Só os pontos, para qualquer API

```python
from mousenoise import generate_path, to_deltas
path = generate_path((100, 300), (900, 250), profile="fast", seed=42, target_width=24, speed=1.2)
for p in path: print(p.t, p.x, p.y)
for dx, dy, t in to_deltas(path): ...
```
```cpp
auto path = mousenoise::generate_path({100, 300}, {900, 250}, mousenoise::profiles::fast(), 42, 24, 1.2);
mousenoise::play(path, [](int x, int y) { /* sua API */ });
mousenoise::play_relative(path, [](int dx, int dy) { /* envio relativo */ });
```

Backends Python: `Win32Backend` (padrão no Windows), `PynputBackend`, `PyAutoGUIBackend` e `CallbackBackend` (suas funções `move`, `position`, `press`, `release`, `move_relative`, ex.: Playwright).

## Perfis

`natural` (padrão) · `precise` (cuidadoso) · `fast` (solto, mais overshoot) · `lazy` (lento, tremidinha no final) · `robotic` (tudo desligado)

![perfis](docs/profiles.svg)

```python
meu = PROFILES["natural"].with_(tremor_px=1.2, hook_chance=1.0)
```
Tabela completa em [SPEC.md §2](SPEC.md#2-perfil).

## Limitações conhecidas

- **Bloqueante:** `move_to`, `play` e `follow` bloqueiam a thread atual até terminar; use `Tracker.step()` no seu próprio loop ou outra thread se precisar.
- **`Mouse` em C++ é só Windows**; em outras plataformas use `generate_path`/`Tracker` + `play`.

## Como funciona

O algoritmo está em **[SPEC.md](SPEC.md)**. Python e C++ usam o mesmo RNG (SplitMix64) na mesma ordem, e o teste de paridade confere ponto a ponto. Quer portar para JS, C#, Rust? Siga o SPEC e adicione ao `tests/test_parity.py`. PRs bem-vindos!

```bash
cpp/build.ps1 ; python -m pytest tests ; python python/examples/visualize.py
```

## Uso responsável

Para automação pessoal, testes de interface, demos, acessibilidade e pesquisa. Respeite os termos de uso: muitos jogos online e plataformas proíbem automação de entrada.

## Licença

[MIT](LICENSE)
