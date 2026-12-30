# MouseNoise — Especificação do algoritmo (v1)

Este documento é a **fonte da verdade**. Toda implementação (Python, C++, e
futuros ports em JS, C#, Rust, Go…) deve seguir estes passos **na mesma ordem
de consumo do RNG**, para que `mesma seed + mesmo perfil + mesmos pontos =
mesma trajetória` em qualquer linguagem. O teste `tests/test_parity.py` cobra
isso com tolerância de 1e-6 px.

Toda aritmética é em `double` (IEEE-754 64 bits).

## 1. Primitivas

### 1.1 RNG — SplitMix64
```
next_u64():  state += 0x9E3779B97F4A7C15            (mod 2^64)
             z = state
             z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9
             z = (z ^ (z >> 27)) * 0x94D049BB133111EB
             return z ^ (z >> 31)
uniform(a,b) = a + (b - a) * ((next_u64() >> 11) * 2^-53)
chance(p)    = uniform(0,1) < p
sign()       = uniform(0,1) < 0.5 ? -1 : +1
below(n)     = next_u64() mod n
```
Vetor de teste (seed 0): `0xE220A8397B1DCDAF`, `0x6E789E6AA1B965F4`.

> ⚠️ **Nunca** combine duas chamadas ao RNG na mesma expressão
> (`sign() * uniform()`): em C/C++ a ordem de avaliação não é definida.

### 1.2 Noise1D (Perlin 1D, 3 oitavas) — consome 256 + 255 + 1 sorteios
```
construtor(rng):
  grad[i] = rng.uniform(-1, 1)          para i = 0..255
  perm = [0..255]; para i = 255 até 1: j = rng.below(i+1); troca perm[i], perm[j]
  perm estendido para 512 (perm[i] = perm[i & 255])
  offset = rng.uniform(0, 1000)

single(x): fl = floor(x); f = x - fl; i0 = int(fl) & 255
           n0 = grad[perm[i0]] * f;  n1 = grad[perm[i0+1]] * (f - 1)
           return 2 * (n0 + fade(f) * (n1 - n0))      fade(t) = t³(t(6t - 15) + 10)
noise(x):  x += offset; soma 3 oitavas (amp 1, .5, .25; freq 1, 2, 4), divide por 1.75,
           clamp em [-1, 1]
```

## 2. Perfil
Campos e padrões (perfil `natural`) — idênticos em todas as linguagens:

| campo | padrão | significado |
|---|---|---|
| fitts_a, fitts_b | 0.10, 0.18 | Lei de Fitts: `T = a + b·log2(D/W + 1)` |
| target_width (W) | 20 | largura efetiva do alvo (px) |
| duration_jitter | 0.15 | ±15% na duração |
| min/max_duration | 0.08 / 2.5 | limites (s) |
| sample_rate | 125 | Hz |
| timing_jitter | 0.15 | variação no intervalo entre amostras |
| speed | 1.0 | multiplicador de velocidade (divide a duração antes do clamp) |
| speed_straightness | 0.7 | quanto a velocidade endireita o caminho; 0 = `speed` só muda o tempo (§3.0) |
| duration | 0 | > 0: tempo total fixo (s), no lugar da Lei de Fitts e de `speed` |
| arc_strength | 0.12 | curvatura (fração da distância) |
| arc_same_side | 0.8 | prob. dos 2 pontos de controle curvarem pro mesmo lado |
| wobble / wobble_max_px / wobble_frequency | 0.025 / 18 / 2.5 | ondulação orgânica |
| tremor_px | 0.6 | tremor da mão |
| peak_velocity_at | 0.42 | onde ocorre o pico de velocidade (0..1) |
| overshoot_chance / min_px / max_px / min_distance | 0.15 / 4 / 14 / 120 | passar do alvo e corrigir (`min_distance` vale também para o undershoot) |
| undershoot_chance / min / max | 0.40 / 0.02 / 0.08 | parar antes do alvo (fração da distância) e completar |
| hook_chance / min_px / max_px / fraction | 0.65 / 2 / 9 / 0.14 | curvinha na chegada |
| settle_time | 0 | s de micro-tremor parado no fim |
| end_spread | 0 | varia o ponto de chegada dentro do alvo: 0 = exato, 1 = todo o `target_width` |
| click_pause_min / max | 0.04 / 0.14 | s entre chegar e apertar o botão (só na execução) |
| click_hold_min / max | 0.06 / 0.13 | s com o botão apertado (só na execução) |
| click_gap_min / max | 0.05 / 0.12 | s entre os cliques de um clique duplo ou triplo (só na execução) |
| scroll_step | 120 | tamanho de um toque da rodinha |
| scroll_tick / scroll_burst / scroll_pause | 0.045 / 5 / 0.22 | s entre toques, toques por sequência, s entre sequências (§3.5) |
| scroll_jitter | 0.35 | variação dos três de cima |

Presets: `natural`, `precise`, `fast`, `lazy`, `robotic` (ver implementações).

Invariantes obrigatórios em `generate_path`: `speed > 0`, `sample_rate > 0`,
`target_width > 0`, `min_duration > 0`, `max_duration >= min_duration` e
`0 <= timing_jitter < 1`, `0 <= undershoot_min <= undershoot_max < 1`,
`0 <= end_spread <= 1`, `speed_straightness >= 0`, `duration >= 0`, tempos de clique e
de rolagem `>= 0`, `scroll_step >= 1` e `0 <= scroll_jitter < 1`. Todos os campos do
perfil e as coordenadas devem ser finitos (sem NaN/infinito). `settle_time` soma ao
tempo total, além de `max_duration` e de `duration`.

## 3. generate_path(start, end, profile, seed)
É `generate_path_through([start, end], profile, seed)` (§3.4).

### 3.0 Velocidade e formato
Antes de sortear a duração, o perfil é ajustado pela velocidade (não consome RNG). Rápido fica
mais reto e limpo; devagar, com mais ondulação e tremor:
```
g = min(2, speed^(-speed_straightness))        # speed 1 → 1; speed 2 → 0,62; speed 0.5 → 1,62
arc_strength, hook_min_px, hook_max_px  *= min(1, g)
wobble, wobble_max_px                   *= g
wobble_frequency, tremor_px             *= max(1, g)
```
O `Tracker` (§3.3) não aplica este ajuste.

Com `duration > 0`, a velocidade sai do tempo pedido: `speed = clamp(a + b·log2(D/W + 1),
min, max) / duration`, antes do ajuste acima.

### Algoritmo
```
D = |end - start|;  se D < 0.5: retorna [(end, t=0)]
rng = Rng(seed)
se end_spread > 0:                                  # 6 sorteios: 3 para x, depois 3 para y
    r = end_spread · W / 2
    end += r · (soma de 3 rng.uniform(-1, 1), soma de 3 rng.uniform(-1, 1)) / 3
    D = |end - start|;  se D < 0.5: retorna [(end, t=0)]
u = (end - start)/D
dur = clamp((a + b·log2(D/W + 1)) · (1 + rng.uniform(-dj, dj)) / speed, min, max)
se duration > 0: dur = duration                     # o sorteio acima acontece do mesmo jeito

amt = 0
se D >= overshoot_min_distance:
    se rng.chance(overshoot_chance):        amt = rng.uniform(ov_min, ov_max)
    senão, se rng.chance(undershoot_chance): amt = -D · rng.uniform(un_min, un_max)

se amt ≠ 0:
    w    = 0.5 se amt > 0, senão 0.25
    side = rng.uniform(-w, w) · amt
    aim  = end + u·amt + perp(u)·side              perp(u) = (-u.y, u.x)
    pts  = segment(start, aim, dur·0.85, hook=não, escala=1,   t0=0)
    dc   = min(dur·0.15 + 0.06/speed, max_duration - dur·0.85)          # nunca passa de max_duration
    # com duration > 0: antes do `segment`, dur -= min(0.06/speed, duration/4); dc = duration - dur·0.85
    lap  = 0.5 · min(dc, dur·0.85)                                # sobreposição dos dois sub-movimentos
    corr = segment(aim,   end, dc + lap, hook=sim, escala=0.3, t0=último t - lap)
    pts  = blend(pts, corr)
senão:
    pts = segment(start, end, dur, hook=sim, escala=1, t0=0)

se settle_time > 0:
    nx = Noise1D(rng); ny = Noise1D(rng)
    k = ceil(settle_time · rate); te = último t
    para i = 1..k: t = te + i/rate; ponto (end + tremor·(nx(12t), ny(12t)), t)
    ponto final (end, te + (k+1)/rate)
```

`blend(first, second)`: com `aim` = último ponto de `first`, cada ponto de `first`
com `t > second[0].t` recebe `+ (second interpolado linearmente em t) - aim`. Depois
entram os pontos de `second` com `t > aim.t + 0.5/rate`, e sempre o último. Assim a
correção emenda numa curva, sem quina nem parada, e o tempo total não muda.

### 3.1 segment(a, b, dur, allow_hook, scale, t0)
```
d = b - a; D = |d|; se D < 0.5: retorna [(a,t0), (b,t0+dur)]
u = d/D; p = (-u.y, u.x)

# arco (Bézier cúbica)
s1 = rng.sign()
s2 = rng.chance(arc_same_side) ? s1 : -s1
arc = arc_strength · D · scale
off1 = s1 · arc · rng.uniform(0.3, 1);  off2 = s2 · arc · rng.uniform(0.3, 1)
k1 = rng.uniform(0.2, 0.4);  k2 = rng.uniform(0.6, 0.8)
c1 = a + d·k1 + p·off1;  c2 = a + d·k2 + p·off2

n_wob = Noise1D(rng); n_tx = Noise1D(rng); n_ty = Noise1D(rng)      # nesta ordem
wob = min(wobble·D, wobble_max_px) · scale

hook = 0
se allow_hook E rng.chance(hook_chance):
    hs = rng.sign(); hm = rng.uniform(hook_min, hook_max)
    hook = hs · hm · min(1, D/150)

n = max(2, ceil(dur · rate)); dt = 1/rate
ts = [0]; acc = 0
repete n vezes: acc += dt·(1 + rng.uniform(-tj, tj)); ts.push(acc)
ts[i] *= dur/acc

expo = ln(0.5) / ln(clamp(peak_velocity_at, 0.05, 0.95))
para i = 0..n:
    i == 0: ponto (a, t0);  i == n: ponto (b, t0 + dur)
    s   = minjerk((ts[i]/dur)^expo)          minjerk(w) = w³(10 + w(-15 + 6w))
    B   = bezier(a, c1, c2, b; s)
    off = wob · sin(π·s) · n_wob(s · wobble_frequency)
    se hook ≠ 0 E s > 1 - hook_fraction:
        q = (s - (1 - hook_fraction)) / hook_fraction
        off += hook · 4q(1 - q)
    tf  = tremor_px · (1 - s^8)
    ponto (B + p·off + tf·(n_tx(12·t), n_ty(12·t)), t0 + t)     t = ts[i]
```

### 3.2 to_deltas(path) — modo relativo
```
c = round(path[0]);  para cada ponto seguinte: n = round(ponto)
se n ≠ c: emite (n - c, t); c = n
```
Arredondamento: metade se afasta do zero (`std::lround`) — **não** use o
`round()` do Python, que arredonda metade para o par.

### 3.3 Tracker(start, profile, seed, lead=1.0, initial_velocity=(0,0)) — alvo em movimento (malha fechada)
Preserva o vetor velocidade `(vx, vy)` quando o alvo se move e projeta o ponto
futuro `(aim_x, aim_y)` pela velocidade estimada `(vgx, vgy)` do alvo:
```
construtor(start, p, seed, lead=1.0, initial_velocity=(0, 0)):
  x, y = start;  vx, vy = initial_velocity;  gx, gy = start;  vgx = vgy = 0;  t = 0
  has_target = falso;  rx, ry = lround(x), lround(y)
  rng = Rng(seed)
  n_wob = Noise1D(rng);  n_tx = Noise1D(rng);  n_ty = Noise1D(rng)   # nesta ordem
  arc_s = rng.sign();  arc_m = rng.uniform(0.4, 1.0)
  arc_bias = arc_s · arc_strength · arc_m
  ov_u = rng.uniform(0.4, 1.0)
  zeta = 1 - 0.75 · overshoot_chance · ov_u
  hook_s = rng.sign();  hook_m = rng.uniform(hook_min_px, hook_max_px) · hook_chance
  hook_px = hook_s · hook_m

wn(D) = 5.8 / clamp((a + b·log2(D/W + 1)) / speed, min_duration, max_duration)

step(target, dt = 1/rate, drift = (0, 0)):
  dx_drift += drift.x · dt;  dy_drift += drift.y · dt
  se não has_target: gx, gy = target; has_target = verdadeiro
  senão:
    shift = |target - (gx, gy)|
    blend = (shift / 3)² se shift < 3 senão 1
    eff_t = (gx, gy) + (target - (gx, gy)) · blend
    raw_v = (eff_t - (gx, gy)) / dt, limitado em módulo a 2500·speed
    alpha = dt / (0.04 + dt)
    vg += alpha · (raw_v - vg);  gx, gy = eff_t
  k = max(1, ceil(dt · rate - 1e-9));  h = dt / k
  repete k vezes:
    t += h;  d = g - (x, y);  D = |d|;  w = wn(D)
    lead_t = clamp(lead · (2·zeta / w), 0, 0.35)
    spd = |v|;  u = v/spd (se spd > 1) senão d/D (se D > 1e-6) senão (1, 0)
    perp = (-u.y, u.x)
    q = min(1, D / (3·W));  hook_off = hook_px · 4q(1 - q)
    aim = g + vg · lead_t + perp · hook_off
    w_damp = w · (1 - 0.50 · overshoot_chance · (1 - q))
    acc = w² · (aim - (x, y)) - 2·zeta·w_damp · v
    lat = w · spd · q · (arc_bias + wobble · 3 · n_wob(t · wobble_frequency))
    lon = w · spd · q · (wobble · 1.5 · n_tx(t · wobble_frequency + 17))
    v += (acc + perp · lat + u · lon) · h;  (x, y) += v · h
  se |g - (x,y)| < 0.5 E |v| < 5 E |vg| < 5 E |drift| == 0:
    (x, y) = g;  v = (0, 0);  retorna (g + (dx_drift, dy_drift), t)
  dist_fade = min(1, |g - (x,y)| / max(1, 0.5·W))
  act = min(1, (|v| · dist_fade + 0.5 · |drift|) / 80)
  drift_out = (dx_drift, dy_drift)
  se |drift_out| > 1e-6 E |drift| > 0:
    du = drift / |drift|;  dp = (-du.y, du.x);  ramp = min(1, |drift_out| / 30)
    lat_off = ramp · wobble · 220 · n_wob(t · wobble_frequency · 1.2)
    lon_off = ramp · wobble · 110 · n_tx(t · wobble_frequency + 17)
    drift_out += dp · lat_off + du · lon_off
  retorna ((x, y) + drift_out + tremor_px · act · (n_tx(12t), n_ty(12t)), t)

step_delta(target, dt, drift = (0, 0)):
  pt = step(target, dt, drift);  nx, ny = lround(pt.x), lround(pt.y)
  emite (nx - rx, ny - ry, pt.t);  rx, ry = nx, ny

step_by(offset, dt, drift = (0, 0)):
  retorna step_delta((x + offset.x, y + offset.y), dt, drift)
```

### 3.4 generate_path_through(points, profile, seed) — vários pontos sem parar
Como o §3, com `points[0]` = partida e `points[-1]` = chegada. Diferenças:

1. **Limpeza**: tira pontos a menos de 0.5 px do anterior e, enquanto restar mais que a
   partida, os últimos a menos de 0.5 px do fim (de novo depois do `end_spread`). Se só
   sobrar a partida, é o §3.
2. **Tempo**: `D` e `u` (erro e correção no fim) são os do último trecho. A duração usa o
   comprimento total `L` e cobra por virada: `turnᵢ = (1 - cos θᵢ)/2` (0 = reto, 1 = meia-volta):
   ```
   nominal = a + b·(Σ turnᵢ·log2(min(Dᵢ₋₁, Dᵢ)/W + 1) + log2(L/W + 1))
   max     = max_duration · (1 + Σ turnᵢ)
   ```
   Pontos a mais numa reta não mudam o tempo.
3. **Forma**: `through(knots, dur, hook)` entra no lugar do `segment` principal, com
   `knots` = pontos + `aim` (ou o fim). A correção continua sendo um `segment`, e `side` é
   limitado a ±W/4.

Invariante: até o alvo, o cursor se afasta no máximo W/2 da linha entre os pontos, mais o tremor.

```
through(knots, dur, allow_hook):
  Dᵢ, uᵢ = tamanho e direção de cada trecho;  at = distância acumulada;  L = at[último]
  v₀ = u₀;  vₙ = uₙ₋₁;  vᵢ = (1 + uᵢ₋₁·uᵢ)/2 · (uᵢ₋₁·Dᵢ + uᵢ·Dᵢ₋₁)/(Dᵢ₋₁ + Dᵢ)
  para cada trecho i:                                       # nesta ordem
      s = rng.sign(); r = rng.uniform(0.3, 1)
      arcᵢ = s · r · min(arc_strength·Dᵢ/2, W/6);  wobᵢ = min(wobble·Dᵢ, wobble_max_px, W/12)
  n_wob = Noise1D(rng); n_tx = Noise1D(rng); n_ty = Noise1D(rng)
  hook: como em §3.1, com D = tamanho do último trecho, limitado a ±W/4
  ts: como em §3.1

  # a amostra mais próxima de cada ponto de passagem cai exatamente nele
  para cada ponto interno j: acha hi com minjerk(hi)·L = at[j] (60 bisseções em [0, 1]; hi = limite superior)
      t = dur · hi^(1/expo);  k = índice em 1..n-1 mais próximo de t (antes de qualquer ajuste)
      se k ainda não foi usado: ts[k] = t

  para cada t de 1 a n-1:
      s = minjerk((t/dur)^expo);  i = trecho que contém s·L;  q = (s·L - at[i])/Dᵢ
      go  = Dᵢ·(q²(3 - 2q) + q(1-q)²·(vᵢ·uᵢ) - q²(1-q)·(vᵢ₊₁·uᵢ))      # avanço ao longo do trecho
      off = 16·q²(1-q)² · (arcᵢ + wobᵢ·n_wob((i + q)·wobble_frequency))
            + bump(q·Dᵢ, vᵢ·perp(uᵢ)) - bump((1-q)·Dᵢ, vᵢ₊₁·perp(uᵢ))
      no último trecho, off += hook como em §3.1, com q no lugar de s
      ponto (pontoᵢ + uᵢ·go + perp(uᵢ)·off + tremor_px·(1 - s⁸)·(n_tx(12t), n_ty(12t)), t)

bump(x, m):  R = min(Dᵢ, (27/4)·(W/8)/|m|);  x >= R ? 0 : m·x·(1 - x/R)²       # máximo: W/8
```

### 3.5 generate_scroll(amount, profile, seed) — rolagem
```
rng = Rng(seed);  left = |round(amount)|;  t = 0;  pos = size = 0
enquanto left > 0:
    se pos == size:                                          # nova sequência
        se já houve toque: t += scroll_pause · (1 + rng.uniform(-j, j)) / speed
        size = max(1, round(scroll_burst · (1 + rng.uniform(-j, j))));  pos = 0
    senão:
        z = 2·pos/size - 1
        t += scroll_tick · (1 + 0.6·z²) · (1 + rng.uniform(-j, j)) / speed
    emite (sinal · min(scroll_step, left), t);  left -= scroll_step;  pos += 1
se duration > 0: todos os tempos *= duration / último t
```

### 3.6 point_in_box(left, top, width, height, seed)
```
ox = soma de 3 rng.uniform(-1, 1);  oy = idem                # ox inteiro antes de oy
x = max(ceil(left), floor(left + width·(0.5 + 0.15·ox)));  y idem com top, height e oy
```

## 4. Por que cada etapa existe
- **Lei de Fitts** — movimentos longos/alvos pequenos demoram mais, como em humanos.
- **Minimum-jerk + time-warp** — perfil de velocidade em sino, assimétrico: acelera rápido, freia devagar.
- **Bézier com arco** — o braço gira no pulso/cotovelo; trajetos retos são raros.
- **Perlin noise** — desvios sem padrão, mas contínuos (nada de "chiado").
- **Tremor** — micro-oscilações de alta frequência, somem ao parar.
- **Overshoot, undershoot e correção** — o primeiro movimento erra um pouco e um segundo, curto, corrige. Parar antes é o mais comum quando se busca precisão; passar do alvo, quando se tem pressa.
- **Hook** — a curvinha pra cima/baixo no final do arraste.
- **Reduzir nas viradas** — ninguém faz uma curva fechada na mesma velocidade de uma reta.
- **Rolagem em sequências** — o dedo empurra a rodinha algumas vezes e precisa voltar.
- **Timing jitter** — eventos de mouse reais não chegam em intervalos perfeitos.
