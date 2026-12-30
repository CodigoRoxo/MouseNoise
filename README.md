<p align="center"><img src="assets/logo.png" alt="MouseNoise" width="600"></p>

# MouseNoise

**Português** · [English](README.en.md)

[![tests](https://github.com/CodigoRoxo/MouseNoise/actions/workflows/tests.yml/badge.svg)](https://github.com/CodigoRoxo/MouseNoise/actions/workflows/tests.yml)

**Movimento de mouse humanizado, com a mesma lógica em várias linguagens.**

Você diz **onde** o mouse tem que chegar e o MouseNoise cuida do **como**: em vez de teleportar ou andar em linha reta, ele gera trajetórias como as de uma mão de verdade.

![preview](docs/preview.svg)

- **Arco natural** (Bézier cúbica)
- **Velocidade em sino** (minimum-jerk): acelera rápido e freia devagar
- **Duração pela Lei de Fitts**: distâncias maiores e alvos menores levam mais tempo
- **Ruído orgânico** (Perlin noise), **tremor da mão** e **jitter de tempo**
- **Erra como gente**: às vezes para um pouco antes ou passa do alvo, e corrige
- **Clique natural**: a espera antes de clicar e o tempo com o botão apertado variam
- **A curvinha no final**: a virada leve pra cima ou pra baixo ao chegar
- **Mouse completo**: clique duplo, arraste, rolagem, caminho por vários pontos e parada no meio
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
![RCS e Move + RCS](docs/rcs.svg)
![perfil de velocidade](docs/velocity.svg)

</details>

**Ir direto para:** [Instalação](#instalação) · [Uso rápido](#uso-rápido) · [Quero… uso…](#quero-uso) · [Estilos](#escolhendo-o-estilo-do-movimento) · [Velocidade](#rápido-sem-parecer-robô) · [Vários pontos](#passar-por-vários-pontos-e-desenhar) · [Rolagem](#rolar-a-página) · [Parar](#parar-no-meio) · [Máximo realismo](#receita-o-mais-realista-possível) · [Ajustes](#ajustes-mais-úteis) · [Navegador](#navegador-playwright) · [Limitações](#limitações-conhecidas)

## Instalação

### Python (3.8 ou mais novo)

```bash
pip install "git+https://github.com/CodigoRoxo/MouseNoise.git#subdirectory=python"
```

Não tem o Git instalado? Use o zip:

```bash
pip install "https://github.com/CodigoRoxo/MouseNoise/archive/refs/heads/main.zip#subdirectory=python"
```

| Sistema | O que mais precisa |
|---|---|
| Windows | Nada. |
| macOS | `pip install pynput` e liberar o terminal em *Ajustes → Privacidade e Segurança → Acessibilidade*. |
| Linux (X11) | `pip install pynput`. No Wayland, o sistema costuma bloquear programas que movem o cursor. |
| Navegador | Nada além do [Playwright](#navegador-playwright) ou do [Selenium](#navegador-selenium). |
| Engine ou outra API | Nada: [ligue suas próprias funções](#qualquer-outra-api). |

### C++17

O jeito mais simples é **copiar o [`mousenoise.hpp`](cpp/include/mousenoise/mousenoise.hpp) para a pasta do seu projeto** e usar `#include "mousenoise.hpp"`. Com CMake, o include ganha a pasta (`#include "mousenoise/mousenoise.hpp"`):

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
mouse.click(300, 300, button="right")
mouse.drag_to(1200, 420)          # arrasta da posição atual até o ponto
mouse.scroll(-600)                # rola para baixo
```
```cpp
#include "mousenoise.hpp"

int main() {
    mousenoise::Mouse mouse(mousenoise::profiles::natural());   // pronto no Windows
    mouse.move_to(800, 400);
    mouse.click(300, 300);
    mouse.drag_to(1200, 420);
    mouse.scroll(-600);
}
```

Quer ver funcionando **sem mexer no seu mouse**? Peça só os pontos:

```python
from mousenoise import generate_path

for p in generate_path((100, 300), (900, 250), seed=42):
    print(f"{p.t:.3f}s  x={p.x:.1f}  y={p.y:.1f}")
```

Ou desenhe o movimento num arquivo de imagem, direto do terminal, para escolher o estilo:

```bash
python -m mousenoise --profile precise --speed 1.5 --set tremor_px=0 --open
python -m mousenoise 100,300 500,100 900,300 --width 40 -o caminho.svg
```

### Métodos da classe `Mouse` (Python)

| Método | O que faz |
|---|---|
| `move_to(x, y)` | Move até o ponto da tela. |
| `move_by(dx, dy)` | Move a partir de onde o cursor está. |
| `move_through([(x1, y1), (x2, y2)])` | [Passa por vários pontos](#passar-por-vários-pontos-e-desenhar) sem parar. |
| `click(x, y, button="left", clicks=1)` | Move e clica. Sem `x` e `y`, clica no lugar. |
| `double_click(x, y)` | Clique duplo. Para triplo, `click(x, y, clicks=3)`. |
| `click_box(left, top, width, height)` | Clica dentro de um elemento, num ponto que varia a cada vez. Aceita também a caixa inteira. |
| `drag_to(x, y, button="left")` | Aperta, move e solta. O botão é solto mesmo se der erro ou Ctrl+C. |
| `scroll(amount)` | [Rola a página](#rolar-a-página): positivo sobe, negativo desce. |
| `hold(button="left")` | Botão apertado só dentro do `with`. Há também `press()` e `release()`. |
| `stop()` | [Interrompe](#parar-no-meio) a ação em andamento. |
| `path_to(x, y)` | Só devolve os pontos, sem mover. |

Os que movem aceitam `target_width` e `speed` ([o que fazem](#mover-até-um-elemento-encontrado-na-tela)), além de `profile` e dos campos soltos ([estilos](#escolhendo-o-estilo-do-movimento)); `scroll` também aceita `speed`, `profile` e campos soltos. A classe `Mouse` do C++ tem os mesmos métodos, menos o `path_to`. No construtor, `seed=42` repete sempre os mesmos movimentos, o que ajuda em testes.

## Quero… uso…

| Quero… | Uso |
|---|---|
| Só mover, sem configurar nada | `mouse.move_to(x, y)` |
| Mover rápido, quase reto | `mouse.move_to(x, y, speed=2)` |
| O mais rápido, ainda natural | `mouse.move_to(x, y, profile="fast", speed=2.5)` |
| Devagar, com mais ruído | `mouse.move_to(x, y, speed=0.5)` |
| Chegar num tempo exato | `mouse.move_to(x, y, duration=0.4)` |
| Clicar num elemento, sabendo a caixa dele | `mouse.click_box(left, top, width, height)` |
| Clique duplo | `mouse.double_click(x, y)` |
| Rolar a página para baixo | `mouse.scroll(-600)` |
| Abrir um menu dentro de outro | `mouse.move_through([(x1, y1), (x2, y2)])` |
| Desenhar com o botão apertado | `with mouse.hold():` |
| Cancelar um movimento no meio | `mouse.stop()` |
| Acertar um alvo pequeno com cuidado | `mouse.click(x, y, profile="precise", target_width=12)` |
| Não clicar sempre no mesmo pixel | `mouse.click(x, y, target_width=40, end_spread=0.7)` |
| Um estilo só para um trecho do código | `with mouse.using("precise"):` |
| Trocar o estilo com o programa rodando | `mouse.profile = "fast"` |
| Nunca passar do alvo | `mouse.move_to(x, y, overshoot_chance=0)` |
| Linha reta, sem humanização | `mouse.move_to(x, y, profile="robotic")` |
| Usar com `await` | `mouse = AsyncMouse()` |
| Automatizar uma página | `playwright_mouse(page)` ou `selenium_mouse(driver)` |
| Ver o movimento antes de usar | `python -m mousenoise --open` |
| Só os pontos, sem mover | `mouse.path_to(x, y)` ou `generate_path(a, b)` |

## Escolhendo o estilo do movimento

Você passa o `(x, y)` e a suavização já vem pronta. O **estilo** pode ser definido em quatro lugares:

**1. Base**, para o projeto inteiro. Crie o mouse uma vez e importe nos outros arquivos:

```python
from mousenoise import PROFILES, Mouse

PROFILES["meu"] = PROFILES["natural"].with_(arc_strength=0.18)   # opcional: estilo com nome próprio
mouse = Mouse(profile="meu", speed=1.2)
```

**2. Na linha**, só para aquele movimento:

```python
mouse.move_to(800, 400, profile="precise")
mouse.click(300, 300, speed=0.8, tremor_px=0)      # qualquer campo do perfil pode ir solto
```

**3. No bloco**, para tudo que estiver dentro dele:

```python
if preenchendo_formulario:
    with mouse.using("precise", speed=0.9):
        mouse.click(400, 250)
        mouse.click(400, 300)
else:
    with mouse.using("fast"):
        mouse.move_to(1200, 600)
```

**4. Com o programa rodando**, por exemplo ao apertar uma tecla (aqui com `pip install pynput`):

```python
from pynput import keyboard

def ao_apertar(tecla):
    if tecla == keyboard.Key.f8:
        mouse.profile = "precise"                  # vale a partir do próximo movimento

keyboard.Listener(on_press=ao_apertar).start()
```

A linha vence o bloco, que vence a base. `speed` multiplica: base `1.2` com `speed=0.5` na linha dá `0.6`. Exemplo completo: [`styles.py`](python/examples/styles.py).

Em C++:

```cpp
mousenoise::Mouse mouse(mousenoise::profiles::natural());        // base
mouse.move_to(800, 400, mousenoise::profiles::precise());        // só nesta linha
{
    auto bloco = mouse.using_profile(mousenoise::profiles::fast());
    mouse.click(300, 300);                                       // só neste bloco
}
mouse.set_profile(mousenoise::profiles::lazy());                 // troca a base
```

### Qual estilo usar?

| Estilo | Como se move | 800 px até um alvo de 20 px |
|---|---|---|
| `natural` (padrão) | Uma pessoa no ritmo do dia a dia | ~1,1 s |
| `precise` | Cuidadoso, quase reto, para alvos pequenos | ~1,4 s |
| `fast` | Usuário rápido, caminho mais reto, passa mais do alvo | ~0,8 s |
| `lazy` | Sem pressa, com mais tremor | ~1,7 s |
| `robotic` | Linha reta, sem variação | ~1,1 s |

### Rápido sem parecer robô

Use o `speed`. Ele não só encurta o tempo: também muda o desenho do caminho. Quanto mais rápido, mais reto e limpo, com só uma leve irregularidade. Quanto mais devagar, mais ondulação e tremor.

![Caminhos com speed 0.4, 1, 2 e 4](docs/speed.svg)

```python
mouse.move_to(800, 400, speed=2)                       # rápido e quase reto
mouse.move_to(800, 400, profile="fast", speed=2.5)     # bem rápido, ainda com aceleração e freada
mouse.move_to(800, 400, speed=0.5)                     # devagar, com mais ruído
```
```cpp
mousenoise::Mouse mouse;
mouse.move_to(800, 400, /*target_width=*/0, /*speed=*/2.0);   // 0 = usa o target_width do perfil
```

| `speed` (`natural`, 800 px) | Tempo | Desvio médio da reta |
|---|---|---|
| `0.5` | 2,2 s | 47 px |
| `1` | 1,1 s | 43 px |
| `2` | 0,55 s | 27 px |
| `3` | 0,37 s | 20 px |
| `5` | 0,22 s | 14 px |

Estudos mostram que [movimentos mais rápidos são mais suaves](https://www.frontiersin.org/journals/human-neuroscience/articles/10.3389/fnhum.2016.00609/full); o quanto o caminho endireita é uma escolha nossa. Para controlar, use `speed_straightness`: `0` faz o `speed` mudar só o tempo, `0.7` é o padrão e `1.5` deixa quase reto já em `speed=2`.

**Precisa de um tempo exato?** Use `duration`, em segundos. O caminho se ajusta: pouco tempo sai mais reto, muito tempo sai mais ondulado.

```python
mouse.move_to(800, 400, duration=0.4)                  # chega em 0,4 s
```
```cpp
mousenoise::Profile p = mousenoise::profiles::natural();
p.duration = 0.4;
mouse.move_to(800, 400, p);
```

Use um ou outro: `speed` e `duration` na mesma linha dão erro.

### Passar por vários pontos e desenhar

`move_through` passa em cima de cada ponto sem parar em nenhum e só reduz nas viradas. Serve para menus em cascata, em que o cursor não pode sair do caminho:

![Menu em cascata e uma estrela desenhada](docs/through.svg)

```python
mouse.move_through([(300, 200), (300, 420), (560, 420)], target_width=24)

with mouse.hold():                                     # desenha com o botão apertado
    mouse.move_through([(600, 300), (700, 420), (560, 380)])
```
```cpp
mouse.move_through({{300, 200}, {300, 420}, {560, 420}}, 24);
{
    auto botao = mouse.hold();                         // solta sozinho no fim do bloco
    mouse.move_through({{600, 300}, {700, 420}, {560, 380}});
}
```

O cursor fica dentro de uma faixa com a largura do `target_width`, medida em volta da linha entre os pontos. Num menu, passe a altura do item. Um valor menor deixa o traço mais fiel; um maior, as viradas mais abertas. Só o erro natural na chegada pode passar alguns pixels do último ponto (`overshoot_chance=0` desliga).

### Rolar a página

`120` equivale a um "clique" da rodinha. Positivo sobe, negativo desce. Os toques saem em sequências curtas, com uma pausa para o dedo voltar:

![Toques da rodinha em cada estilo](docs/scroll.svg)

```python
mouse.scroll(-600)                                     # 5 toques para baixo
mouse.scroll(-2400, profile="precise")                 # como quem está lendo
mouse.scroll(-600, duration=0.5)                       # em meio segundo
mouse.scroll(240, horizontal=True)                     # para a direita
```
```cpp
mouse.scroll(-600);
mouse.scroll(-2400, mousenoise::profiles::precise());
mouse.scroll(240, /*horizontal=*/true);
```

Para ajustar o ritmo: `scroll_tick` (tempo entre toques), `scroll_burst` (toques por sequência) e `scroll_pause` (pausa entre sequências).

### Parar no meio

`stop()` interrompe a ação em andamento. Chame de outra thread ou de um atalho de teclado (aqui com `pip install pynput`):

```python
from mousenoise import MovementStopped
from pynput import keyboard

def ao_apertar(tecla):
    if tecla == keyboard.Key.esc:
        mouse.stop()

keyboard.Listener(on_press=ao_apertar).start()
try:
    mouse.click(900, 500)
except MovementStopped:
    print("Parou antes de clicar.")
```

Quem estava movendo recebe `MovementStopped`: o clique que viria depois não acontece e o botão apertado é solto. Se não houver nada em andamento, `stop()` não faz nada e devolve `False`; para encerrar um laço inteiro, marque também uma variável sua. Em C++ é igual, com `mousenoise::MovementStopped`.

### Receita: o mais realista possível

O `natural` já vem calibrado. Para ir além, informe o tamanho real do alvo, deixe o ponto de chegada variar e dê um tempo entre as ações, como quem está lendo a tela:

```python
import random
import time

from mousenoise import Mouse

mouse = Mouse(profile="natural")                   # sem seed: cada execução sai diferente

def clicar(x, y, w, h):
    """x, y, w, h: posição e tamanho do elemento na tela."""
    mouse.click_box(x, y, w, h)                    # ponto e cuidado saem do tamanho
    time.sleep(random.uniform(0.4, 1.5))           # pausa antes da próxima ação

clicar(700, 480, 120, 40)
```

- **O tamanho do alvo é o que mais conta:** é ele que faz um botão grande ser alcançado rápido e um ícone pequeno exigir cuidado. O `click_box` já cuida disso; com `click`, passe o `target_width`.
- **Com `click` e `end_spread`, passe sempre o tamanho real.** O padrão é 20 px, e num alvo menor que isso o clique pode cair fora.
- **Só aumente o `speed` se precisar:** com `1.2`, o `natural` já passa do ritmo da maioria das pessoas. O caminho se ajusta sozinho à velocidade.
- **Não exagere no tremor e na curva.** Valores altos parecem mais artificiais, não menos.

### Ajustes mais úteis

| Campo | O que muda | `natural` |
|---|---|---|
| `speed` | Velocidade geral; também [endireita o caminho](#rápido-sem-parecer-robô) | `1.0` |
| `speed_straightness` | Quanto a velocidade endireita o caminho | `0.7` |
| `duration` | Tempo total fixo, em s (`0` = calcula pela distância e pelo alvo) | `0` |
| `arc_strength` | Quanto a trajetória curva (`0` = reta) | `0.12` |
| `wobble` | Ondulação do caminho | `0.025` |
| `tremor_px` | Tremor da mão, em px | `0.6` |
| `overshoot_chance` | Chance de passar do alvo e voltar | `0.15` |
| `undershoot_chance` | Chance de parar antes e completar | `0.40` |
| `end_spread` | Varia o ponto de chegada dentro do alvo: `0` = sempre exato, `1` = usa todo o `target_width` | `0` |
| `click_pause_min` / `click_pause_max` | Espera entre chegar e clicar, em s | `0.04` / `0.14` |
| `click_hold_min` / `click_hold_max` | Tempo com o botão apertado, em s | `0.06` / `0.13` |
| `click_gap_min` / `click_gap_max` | Espera entre os cliques de um clique duplo, em s | `0.05` / `0.12` |
| `scroll_tick` / `scroll_burst` / `scroll_pause` | Tempo entre toques, toques por sequência e pausa entre sequências | `0.045` / `5` / `0.22` |

> **De onde vêm os números?** O ritmo foi ajustado para ficar perto do que estudos com mouse medem: em testes no padrão ISO 9241-9, as pessoas [raramente passam de 5 bits/s](https://yorku.ca/mack/hfes2009.html). O `natural` faz cerca de 4,8. Os tempos de clique e de rolagem são uma estimativa: não achamos um estudo com esses valores. O conjunto ainda não foi comparado com gravações de pessoas reais.

## Mais exemplos

### Navegador (Playwright)

Os eventos vão direto para a página, inclusive em modo headless, e o mouse do seu computador fica livre:

```python
from mousenoise import playwright_mouse

mouse = playwright_mouse(page, profile="natural")
mouse.click_box(page.locator("button").bounding_box())
mouse.scroll(-600)                                         # no navegador, a unidade é px
```

Na versão assíncrona do Playwright, é igual, com `await`:

```python
from mousenoise import async_playwright_mouse

mouse = async_playwright_mouse(page)
await mouse.click_box(await page.locator("button").bounding_box())
```

Exemplo completo, pronto para rodar: [`playwright_click.py`](python/examples/playwright_click.py).

### Navegador (Selenium)

```python
from mousenoise import element_box, selenium_mouse

mouse = selenium_mouse(driver)
mouse.click_box(element_box(driver.find_element("css selector", "button")))
```

Use `element_box`, e não `element.rect`: o segundo conta a partir do topo da página e erra depois de rolar.

### Qualquer outra API

O `CallbackBackend` liga o MouseNoise às suas próprias funções. Só `move` é obrigatória:

```python
from mousenoise import CallbackBackend, Mouse

mouse = Mouse(CallbackBackend(
    move=lambda x, y: print("mover", x, y),
    press=lambda button: print("apertar", button),
    release=lambda button: print("soltar", button),
    scroll=lambda dx, dy: print("rolar", dx, dy),          # dy > 0 sobe
))
mouse.click(300, 200)
```

Em C++, fora do Windows ou numa engine, é a mesma ideia:

```cpp
mousenoise::Backend b;
b.move    = [](int x, int y) { /* sua API */ };
b.press   = [](mousenoise::Button botao) { /* sua API */ };
b.release = [](mousenoise::Button botao) { /* sua API */ };
mousenoise::Mouse mouse(b, mousenoise::profiles::natural());
mouse.click(300, 200);
```

### Sem travar o seu programa

Os movimentos da classe `Mouse` são bloqueantes. Com `asyncio`, use `AsyncMouse`, que tem os mesmos métodos:

```python
from mousenoise import AsyncMouse

mouse = AsyncMouse(profile="natural")
await mouse.click(300, 300)
async with mouse.hold():
    await mouse.move_through([(300, 200), (420, 260)])
```

Cancelar a tarefa interrompe o movimento e solta o botão. Em interface gráfica, rode em outra thread:

```python
threading.Thread(target=mouse.move_to, args=(800, 400)).start()       # Tkinter, Qt...
```

## Guia rápido por caso de uso (Qual função usar?)

Você **não precisa** saber largura ou altura (`w, h`) do alvo para usar o MouseNoise — `target_width` é 100% opcional (padrão `20 px`). Se você só tem **um ponto `(x, y)`** ou **um deslocamento `(dx, dy)`** (ex.: um ponto específico do alvo como cabeça/peito, ou um ícone), basta passar o ponto:

| Caso de uso | Função recomendada | Como funciona |
|---|---|---|
| **1. Automação 2D (ir do cursor atual até um ponto fixo `(x, y)`)** | `mouse.move_to(x, y)` | Calcula a curva inteira e move o cursor da tela até `(x, y)`. |
| **2. Câmera 3D / Raw Input (puxada única até um deslocamento `(dx, dy)`)** | `mouse.move_by(dx, dy)` *(com `relative=True`)* | Envia deltas inteiros `(dx, dy)` cuja soma chega exatamente ao ponto B, sem flickering no final. |
| **3. Alvo em movimento / botão segurado (ponto `(dx, dy)` relativo ao centro da câmera 3D)** | `tracker.step_by({dx, dy}, dt)` | Passo a passo por frame: preserva velocidade, prevê ponto futuro, faz vento 2D + voltinha na chegada e não treme quando chega no ponto. |
| **4. Puxar pro ponto B + arraste pra baixo (RCS/drift) AO MESMO TEMPO** | `tracker.step_by({dx, dy}, dt, /*drift=*/{0, vel_y})` | Soma o puxo até o alvo com o arraste contínuo para baixo **no mesmo acumulador sub-pixel** e mesmo vento 2D. |
| **5. Só o arraste contínuo pra baixo humanizado (sem alvo)** | `tracker.step_by({0, 0}, dt, /*drift=*/{0, vel_y})` | Desce na velocidade `vel_y` (px/s) com micro-oscilação lateral humana e tremor contínuo. |
| **6. Botão/caixa onde você também tem `(w, h)`** | `mouse.move_to(cx, cy, target_width=min(w, h))` | Ajusta automaticamente a velocidade pela Lei de Fitts (alvos menores = aproximação mais cuidadosa). |

> **Por que o MouseNoise não dá *flickering* (aqueles "pulinhos" no final) como suavizações baseadas em `steps`?**
> Suavizações comuns dividem `(alvo - atual) / steps` em inteiros a cada frame: quando faltam poucos pixels, a divisão trunca ou oscila `+1 / -1 px` em cima do ponto final. O `MouseNoise` integra velocidade contínua em ponto flutuante (`double`), acumula sub-pixels via `lround`, **suaviza o tremor proporcionalmente à distância na chegada** (`dist_fade`) e possui **filtro anti-flickering** para micro-ruídos (`< 2 px`) da detecção.

## Mover até um elemento encontrado na tela

```python
x, y, w, h = localizar_elemento()                  # sua detecção (bounding box)
mouse.move_to(x + w / 2, y + h / 2, target_width=min(w, h))
```

| Parâmetro | Efeito |
|---|---|
| `target_width` | Tamanho do alvo em px. Alvos menores levam mais tempo (Lei de Fitts). |
| `speed` | Multiplicador: `2.0` leva metade do tempo, `0.5` o dobro (sempre entre `min_duration` e `max_duration` do perfil, 0,08 s e 2,5 s por padrão). |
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

Quando o alvo se mexe enquanto o botão continua pressionado, use `Tracker` (passo a passo) ou `mouse.follow` / `mouse.follow_by`: em vez de parar e recomeçar do zero, o cursor **preserva o vetor velocidade atual**, aplica **vento 2D + voltinha na chegada** e aponta para o **ponto futuro estimado** da nova posição do alvo.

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
#include "mousenoise.hpp"

mousenoise::Tracker tracker({100, 300}, mousenoise::profiles::natural(), /*seed=*/42);
auto pt = tracker.step({alvo_x, alvo_y});        // ou tracker.step_delta(...) / tracker.step_by({dx, dy})
```

---

## Câmera 3D (mira fixa no centro da tela) vs. Desktop 2D

No desktop 2D (como no Paint ou navegador), quando você envia `dx = +10`, **o cursor anda** `+10 px` na tela e o alvo continua na coordenada fixa dele.

Já em uma **câmera 3D** (Raw Input):
- O mouse/mira **nunca sai do centro da tela** `(centro_x, centro_y)`.
- Quando você envia `MOUSEEVENTF_MOVE` com `(dx, dy)`, é **o mundo 3D que gira no sentido oposto**, trazendo o alvo para perto do centro da tela.

Por isso, em câmera centralizada, a cada frame você calcula o **offset** (distância restante do alvo até o centro da tela) e usa **`tracker.step_by({offset_x, offset_y}, dt)`**:

```cpp
mousenoise::Tracker tr({0.0, 0.0}, mousenoise::profiles::natural());

while (GetAsyncKeyState(VK_XBUTTON1) & 0x8000) {
    double offset_x = (alvo_tela_x - centro_x) * escala_sens;
    double offset_y = (alvo_tela_y - centro_y) * escala_sens;

    auto d = tr.step_by({offset_x, offset_y}, 0.008);
    // envie (d.dx, d.dy) via SendInput(MOUSEEVENTF_MOVE)
}
```

### Por que o `step_by` não se confunde quando a câmera gira?
Internamente, `step_by({offset_x, offset_y})` faz `step_delta({tr.x + offset_x, tr.y + offset_y})`:
- `tr.x` e `tr.y` guardam o **total acumulado que a sua câmera já girou** desde que o botão foi pressionado.
- Se a câmera girou `+30` para a direita (`tr.x` subiu `+30`), a imagem do alvo na tela ficou `30` mais perto do centro (`offset_x` caiu `-30`).
- A soma `tr.x + offset_x` permanece **constante** se o alvo estiver parado no mundo 3D, e só muda se o **próprio alvo estiver andando no mundo**! Assim o `Tracker` estima a velocidade real do alvo e calcula o ponto futuro sem ser enganado pelo giro da própria câmera.

---

## Velocidade de puxo, DPI alta e continuidade com a mão do usuário

Como o movimento gerado não vem da mão física do usuário, existem 3 ajustes para evitar qualquer contraste brusco de velocidade entre o movimento manual anterior e o início do `MouseNoise`:

1. **Herdar a velocidade em que a mão já estava (`HandMonitor` + `initial_velocity`)**:
   Se o usuário já estava movendo o mouse físico a `1500 px/s` no instante em que apertou o botão, começar o `Tracker` com velocidade `(0, 0)` causaria uma "freada" artificial nos primeiros milissegundos. Use `HandMonitor` para medir a velocidade e o ritmo (`speed`) da mão do player e passe em `initial_velocity`:
   ```python
   from mousenoise import HandMonitor, Tracker

   hand = HandMonitor()
   # enquanto o botão NÃO está pressionado, alimente com a posição/delta do mouse do usuário:
   hand.observe_position((mouse_x, mouse_y), dt=0.008)

   # quando o botão for pressionado, o Tracker herda a velocidade e o speed reais do player:
   tracker = Tracker(
       start=(0, 0),
       profile="natural",
       speed=hand.speed_multiplier(),
       initial_velocity=hand.velocity(),
   )
   ```
   ```cpp
   mousenoise::HandMonitor hand;
   hand.observe_position(mouse.position(), 0.008);

   mousenoise::Profile p = mousenoise::profiles::natural();
   p.speed = hand.speed_multiplier();
   mousenoise::Tracker tr({0, 0}, p, mousenoise::random_seed(), /*lead=*/1.0, hand.velocity());
   ```
2. **Ritmo do usuário (`speed`)**:
   A velocidade do puxo segue a Lei de Fitts ($T = (a + b \log_2(D/W + 1)) / \text{speed}$): longe do alvo o puxo acelera rápido e perto do alvo freia suavemente. Se o usuário tem a mão naturalmente rápida, aumente `speed` (ex.: `speed = 1.4` a `2.0`) ou use o perfil `fast`.
3. **Escala DPI × Sensibilidade (`escala_sens`) em câmeras 3D**:
   Quem usa **DPI muito alta** com sensibilidade baixa dentro do aplicativo precisa de mais *counts* de `SendInput` para girar a mesma quantidade de pixels na tela. Multiplicar `(alvo_tela_x - centro_x)` por `escala_sens` (a razão `counts / pixel` daquela configuração) faz o `Tracker` escalar automaticamente a força da mola para percorrer os counts extras no mesmo tempo humano.

---

## Arraste contínuo para baixo (Só RCS) e Move + RCS combinados

![RCS e Move + RCS](docs/rcs.svg)

O próprio `Tracker` aceita um vetor `drift = (vx_drift, vy_drift)` em `px/s` direto no `step`, `step_delta` e `step_by`. Isso aplica **oscilação lateral orgânica (Perlin 1D), variação longitudinal de ritmo e tremor** ao arraste para baixo, e permite combiná-lo com o puxo até o ponto B compartilhando **o mesmo acumulador sub-pixel**:

### Caso A: Só o RCS (arraste contínuo humanizado para baixo, sem alvo)
Passe `offset = (0, 0)` e defina a velocidade de descida em `drift = (0, vel_y)`:

```python
from mousenoise import Tracker

tr = Tracker(profile="natural")
while botao_tiro_pressionado():
    # Desce a 180 px/s com micro-ondulação lateral orgânica e tremor da mão
    dx, dy, _ = tr.step_by((0.0, 0.0), dt=0.008, drift=(0.0, 180.0))
    if dx or dy:
        enviar_mouse_relativo(dx, dy)
    esperar(0.008)
```
```cpp
#include "mousenoise.hpp"

mousenoise::Tracker tr({0.0, 0.0}, mousenoise::profiles::natural());
while (GetAsyncKeyState(VK_LBUTTON) & 0x8000) {
    auto d = tr.step_by({0.0, 0.0}, 0.008, /*drift=*/{0.0, 180.0});
    if (d.dx != 0 || d.dy != 0) enviar_mouse_relativo(d.dx, d.dy);
    mousenoise::precise_sleep(0.008);
}
```

### Caso B: Move até o alvo + RCS ao mesmo tempo
Passe o `offset` do alvo `(offset_x, offset_y)` relativo ao centro da câmera 3D **e** o vetor `drift` na mesma chamada:

```python
from mousenoise import Tracker

tr = Tracker(profile="natural")
while botao_pressionado():
    offset_x, offset_y = detectar_offset_alvo()  # distância do alvo até o centro da tela
    rcs_y = 160.0 if atirando() else 0.0         # ativa o RCS junto quando estiver atirando

    dx, dy, _ = tr.step_by((offset_x, offset_y), dt=0.008, drift=(0.0, rcs_y))
    if dx or dy:
        enviar_mouse_relativo(dx, dy)
    esperar(0.008)
```
```cpp
#include "mousenoise.hpp"

mousenoise::Tracker tr({0.0, 0.0}, mousenoise::profiles::natural());
while (GetAsyncKeyState(VK_XBUTTON1) & 0x8000) {
    auto [offset_x, offset_y] = detectar_offset_alvo();
    double rcs_y = (GetAsyncKeyState(VK_LBUTTON) & 0x8000) ? 160.0 : 0.0;

    // Puxa pro alvo E puxa pra baixo ao mesmo tempo no mesmo acumulador sub-pixel!
    auto d = tr.step_by({offset_x, offset_y}, 0.008, /*drift=*/{0.0, rcs_y});
    if (d.dx != 0 || d.dy != 0) enviar_mouse_relativo(d.dx, d.dy);
    mousenoise::precise_sleep(0.008);
}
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

Backends Python: `Win32Backend` (padrão no Windows), `PynputBackend`, `PyAutoGUIBackend` e `CallbackBackend` (suas funções `move`, `position`, `press`, `release`, `move_relative`, `scroll`, ex.: Playwright).

## Perfis

Quando usar cada um: [Qual estilo usar?](#qual-estilo-usar)

![perfis](docs/profiles.svg)

```python
from mousenoise import PROFILES, Mouse

meu = PROFILES["natural"].with_(tremor_px=1.2, hook_chance=1.0)
mouse = Mouse(profile=meu)
```
Tabela completa em [SPEC.md §2](SPEC.md#2-perfil).

## Limitações conhecidas

- **Bloqueante:** `move_to`, `play` e `follow` bloqueiam a thread atual até terminar; use `Tracker.step()` no seu próprio loop ou outra thread se precisar.
- **Rolagem fora do Windows:** o sistema só aceita "cliques" inteiros da rodinha. Um valor que não seja múltiplo de 120 é guardado e completa a rolagem seguinte.
- **`Mouse` em C++ já vem pronto só no Windows.** Em outros sistemas, [passe suas funções](#qualquer-outra-api).
- **Selenium é mais lento:** cada ponto é um pedido ao navegador, então movimentos muito rápidos podem demorar um pouco mais que o previsto.
- **O overshoot passa alguns pixels do alvo.** Em alvos colados na borda da tela isso pode atrapalhar, principalmente no modo relativo. Desligue com `PROFILES["natural"].with_(overshoot_chance=0)`.
- **Modo relativo na área de trabalho:** com "Aprimorar precisão do ponteiro" ligado, o Windows acelera os deltas e o cursor não para no ponto exato. Na área de trabalho, use o modo absoluto (padrão).
- **Vários monitores com escalas diferentes:** o Windows pode converter as coordenadas entre eles. Confira o ponto antes de clicar.

## Como funciona

O algoritmo está em **[SPEC.md](SPEC.md)**. Python e C++ usam o mesmo RNG (SplitMix64) na mesma ordem, e o teste de paridade confere ponto a ponto. Quer portar para JS, C#, Rust? Siga o SPEC e adicione ao `tests/test_parity.py`. PRs bem-vindos!

Para rodar os testes no Windows (com Visual Studio):

```powershell
./cpp/build.ps1
python -m pip install pytest
python -m pytest tests
```

No Linux e no macOS, compile o C++ com CMake antes do `pytest`:

```bash
cmake -S cpp -B cpp/build -DCMAKE_BUILD_TYPE=Release && cmake --build cpp/build
```

Nenhum teste mexe no seu mouse. As imagens da documentação saem de `python python/examples/visualize.py`.

## Uso responsável

Para automação pessoal, testes de interface, demos, acessibilidade e pesquisa. Respeite os termos de uso: muitos jogos online e plataformas proíbem automação de entrada.

## Licença

[MIT](LICENSE)
