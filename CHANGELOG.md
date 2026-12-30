# Changelog

## [0.6.0] - 2026-12-30

- **`AsyncMouse`**: os mesmos métodos com `await`. Cancelar a tarefa interrompe o movimento e solta o botão.
- **Navegador sem configuração**: `playwright_mouse(page)`, `async_playwright_mouse(page)` e `selenium_mouse(driver)`, com clique duplo e rolagem funcionando.
- **`click_box` aceita a caixa inteira**: `mouse.click_box(locator.bounding_box())` ou o `locateOnScreen()` do pyautogui.
- **Pré-visualização**: `python -m mousenoise --profile precise --open` desenha o movimento sem mexer no mouse.
- **`Mouse` em C++ em qualquer sistema**, com um `Backend` seu. No Windows, nada muda para quem já usa, a não ser `press()` e `release()`, que deixaram de ser `static`.
- Publicação automática no PyPI ao criar uma release (`publish.yml`).
- **macOS**: os pontos saíam em rajadas, porque a espera do sistema acorda atrasada. Agora o ritmo é regular.

## [0.5.0] - 2026-12-30

Tudo em Python e C++. As trajetórias de `move_to` com a mesma seed não mudaram.

- **Rolagem**: `mouse.scroll(-600)`, em toques irregulares com pausa entre as sequências, vertical ou horizontal. Novos campos `scroll_step`, `scroll_tick`, `scroll_burst`, `scroll_pause` e `scroll_jitter`. Só os pontos: `generate_scroll`.
- **Vários pontos sem parar**: `mouse.move_through([...])` passa em cima de cada ponto e só reduz nas viradas (SPEC §3.4). Só os pontos: `generate_path_through`.
- **Tempo exato**: `duration=0.4` na linha, no bloco ou na base. O caminho se ajusta ao tempo pedido.
- **Clique duplo e triplo**: `mouse.double_click(x, y)` e `clicks=3`. Novos campos `click_gap_min` e `click_gap_max`.
- **Clicar numa caixa**: `mouse.click_box(left, top, width, height)` varia o ponto, sempre dentro dela, e ajusta o cuidado ao tamanho. Só o ponto: `point_in_box`.
- **Botão segurado**: `with mouse.hold():` (em C++, `auto botao = mouse.hold();`), além de `press()` e `release()`.
- **Parar no meio**: `mouse.stop()` interrompe a ação em andamento com `MovementStopped`, sem clicar e sem deixar botão preso.
- **`CallbackBackend`** aceita `scroll=`; `mouse.click_count` informa o número do clique para APIs que pedem isso, como o Playwright.
- Backend próprio só precisa do novo método `scroll(dx, dy)` se for usar a rolagem.

## [0.4.0] - 2026-12-22

- **A velocidade muda o caminho**: com `speed` alto, a trajetória fica mais reta e limpa; com `speed` baixo, mais ondulada e trêmula. Antes o `speed` só mudava o tempo. O novo campo `speed_straightness` controla a intensidade (`0` volta ao comportamento antigo).
- **`fast` mais reto**: menos curva, ondulação e gancho no final. Antes era o estilo que mais curvava.
- **Correção sem quina**: ao errar o alvo e corrigir, os dois movimentos agora se emendam numa curva, em vez de parar e virar.
- A mesma seed gera trajetórias diferentes das versões anteriores.

## [0.3.0] - 2026-12-22

### Movimento mais humano
- **Ritmo recalibrado**: os perfis estavam rápidos demais (`natural` a ~7 bits/s e `fast` a ~11, quando pessoas raramente passam de 5). Agora `natural` faz ~4,8, `precise` ~3,8, `fast` ~6,4 e `lazy` ~3. **Os movimentos ficaram mais demorados**; para o ritmo antigo, use `speed=1.5` (`natural`) ou `speed=1.8` (`fast`).
- **Undershoot** (`undershoot_chance`, `undershoot_min`, `undershoot_max`): parar um pouco antes do alvo e completar, o erro mais comum quando se busca precisão.
- **Clique variável** (`click_pause_*`, `click_hold_*`): antes a espera era zero e o botão ficava sempre 70 ms apertado.
- **`end_spread`** (desligado por padrão): varia o ponto de chegada dentro do alvo.
- `speed` agora acelera também a correção final, que tinha 60 ms fixos.
- A mesma seed gera trajetórias diferentes das versões anteriores.

### Estilos
- **Na linha**: `mouse.move_to(x, y, profile="precise", tremor_px=0)`.
- **No bloco**: `with mouse.using("fast", speed=1.3):`. Em C++, `auto bloco = mouse.using_profile(...)`.
- **Na base**: `Mouse(profile="natural", speed=1.2)` e troca com o programa rodando por `mouse.profile = "precise"`. Em C++, `mouse.set_profile(...)`.
- Campo de perfil com nome errado agora mostra as opções.

## [0.2.0] - 2026-12-22

### Revisão geral
- **Movimento em rajadas no Windows com Python 3.8 a 3.10**: `time.sleep()` só acordava a cada ~15,6 ms e os pontos saíam em grupos. A espera agora é precisa nessas versões.
- **Botão preso**: `click` e `drag_to` soltam o botão mesmo com Ctrl+C ou erro no meio (Python e C++). Parâmetro inválido em `drag_to` falha antes de apertar.
- **`click(x)` sem `y`** agora é erro, em vez de clicar onde o cursor estiver.
- **NaN e infinito** são recusados em coordenadas e campos do perfil (Python e C++).
- **`max_duration`** vale também com overshoot, que passava do limite em até 60 ms. Para a mesma seed, só mudam trajetórias que estouravam o limite.
- **Erros mais claros** em `Mouse("natural")` (use `profile=`), perfil inexistente e botão desconhecido. No Linux sem tela, a escolha automática do backend não quebra mais.
- **C++**: `click` e `drag_to` aceitam `Button::left/right/middle`, e `click()` sem coordenadas clica no lugar.
- **Projeto**: README em inglês, exemplo com Playwright, tipos publicados (`py.typed`), licença no pacote e testes automáticos em Windows, Linux e macOS.

### Adicionado
- **`Tracker` para alvos em movimento (Python e C++17, SPEC §3.3)**: controlador em malha fechada que preserva o vetor velocidade instantânea `(vx, vy)` quando o alvo muda de posição, aplica vento 2D + voltinha na chegada, filtro anti-flickering (`< 2 px`), `initial_velocity` e projeta o ponto futuro `(aim_x, aim_y)` a partir da velocidade estimada `(vgx, vgy)` do alvo.
- **Arraste combinado (`drift`) nativo no `Tracker`**: parâmetro `drift = (vx_drift, vy_drift)` em `step()`, `step_delta()` e `step_by()` para somar puxo até o ponto B + arraste contínuo para baixo no mesmo acumulador sub-pixel.
- **`HandMonitor` (Python e C++17) e `precise_sleep` (C++17)**: medição automática da velocidade instantânea e multiplicador `speed` da mão do usuário, além de espera híbrida sub-milissegundo sem o salto de `15.6 ms` do timer padrão do Windows.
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
