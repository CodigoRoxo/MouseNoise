// MouseNoise — movimento de mouse humanizado (C++17, header-only).
// Implementa SPEC.md. Mesma seed => mesma trajetória que a versão Python.
//
//   #include "mousenoise.hpp"
//   auto path = mousenoise::generate_path({100, 300}, {900, 250}, mousenoise::profiles::natural(), 42);
//   for (auto& p : path) { /* espere até p.t e mova para (p.x, p.y) */ }
//
// Para mover o mouse de verdade: mousenoise::Mouse (pronto no Windows; em outros sistemas e
// engines, com as suas funções num mousenoise::Backend).
#pragma once

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <functional>
#include <initializer_list>
#include <optional>
#include <random>
#include <stdexcept>
#include <thread>
#include <utility>
#include <vector>

namespace mousenoise {

constexpr double kPi = 3.14159265358979323846;

// ---------------------------------------------------------------- RNG (SPEC §1)
class Rng {
public:
    explicit Rng(uint64_t seed) : state_(seed) {}
    uint64_t next_u64() {
        state_ += 0x9E3779B97F4A7C15ULL;
        uint64_t z = state_;
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
        z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
        return z ^ (z >> 31);
    }
    double uniform(double a = 0.0, double b = 1.0) {
        return a + (b - a) * (static_cast<double>(next_u64() >> 11) * (1.0 / 9007199254740992.0));
    }
    bool chance(double p) { return uniform() < p; }
    double sign() { return uniform() < 0.5 ? -1.0 : 1.0; }
    uint64_t below(uint64_t n) { return next_u64() % n; }

private:
    uint64_t state_;
};

// ---------------------------------------------------------------- Noise (SPEC §1)
class Noise1D {
public:
    explicit Noise1D(Rng& rng) {
        for (int i = 0; i < 256; ++i) grad_[i] = rng.uniform(-1.0, 1.0);
        int perm[256];
        for (int i = 0; i < 256; ++i) perm[i] = i;
        for (int i = 255; i > 0; --i) {
            int j = static_cast<int>(rng.below(static_cast<uint64_t>(i + 1)));
            std::swap(perm[i], perm[j]);
        }
        for (int i = 0; i < 512; ++i) perm_[i] = perm[i & 255];
        offset_ = rng.uniform(0.0, 1000.0);
    }
    double operator()(double x) const {
        x += offset_;
        double total = 0, amp = 1, freq = 1, norm = 0;
        for (int o = 0; o < 3; ++o) {
            total += single(x * freq) * amp;
            norm += amp;
            amp *= 0.5;
            freq *= 2.0;
        }
        return std::clamp(total / norm, -1.0, 1.0);
    }

private:
    static double fade(double t) { return t * t * t * (t * (t * 6.0 - 15.0) + 10.0); }
    double single(double x) const {
        double fl = std::floor(x);
        double f = x - fl;
        int i0 = static_cast<int>(static_cast<long long>(fl) & 255);
        double g0 = grad_[perm_[i0]], g1 = grad_[perm_[i0 + 1]];
        double n0 = g0 * f, n1 = g1 * (f - 1.0);
        return 2.0 * (n0 + fade(f) * (n1 - n0));
    }
    double grad_[256];
    int perm_[512];
    double offset_;
};

// ---------------------------------------------------------------- Profile (SPEC §2)
struct Profile {
    double fitts_a = 0.10, fitts_b = 0.18, target_width = 20.0;
    double duration_jitter = 0.15, min_duration = 0.08, max_duration = 2.5;
    double sample_rate = 125.0, timing_jitter = 0.15;
    double speed = 1.0;  // multiplicador de velocidade (2.0 = metade do tempo)
    double speed_straightness = 0.7;  // quanto a velocidade endireita o caminho (0 = só muda o tempo)
    double duration = 0.0;  // > 0 = tempo total fixo (s), no lugar da Lei de Fitts e de `speed`
    double arc_strength = 0.12, arc_same_side = 0.8;
    double wobble = 0.025, wobble_max_px = 18.0, wobble_frequency = 2.5;
    double tremor_px = 0.6;
    double peak_velocity_at = 0.42;
    double overshoot_chance = 0.15, overshoot_min_px = 4.0, overshoot_max_px = 14.0;
    double overshoot_min_distance = 120.0;  // vale também para o undershoot
    // Parar um pouco antes do alvo e completar (min/max: fração da distância que falta).
    double undershoot_chance = 0.40, undershoot_min = 0.02, undershoot_max = 0.08;
    double hook_chance = 0.65, hook_min_px = 2.0, hook_max_px = 9.0, hook_fraction = 0.14;
    double settle_time = 0.0;
    double end_spread = 0.0;  // 0 = termina exato no ponto; 1 = espalha por todo o target_width
    // Clique (s): espera entre chegar e apertar, e tempo com o botão apertado.
    double click_pause_min = 0.04, click_pause_max = 0.14;
    double click_hold_min = 0.06, click_hold_max = 0.13;
    double click_gap_min = 0.05, click_gap_max = 0.12;  // entre os cliques de um clique duplo ou triplo
    // Rolagem: toques em sequências curtas, com pausa para o dedo voltar.
    double scroll_step = 120.0;   // tamanho de um toque (120 = um "clique" da rodinha)
    double scroll_tick = 0.045;   // s entre toques da mesma sequência
    double scroll_burst = 5.0;    // toques por sequência
    double scroll_pause = 0.22;   // s entre sequências
    double scroll_jitter = 0.35;  // variação dos três de cima
};

namespace profiles {
inline Profile natural() { return {}; }
inline Profile precise() {
    Profile p; p.fitts_a = 0.12; p.fitts_b = 0.23; p.arc_strength = 0.06; p.wobble = 0.012;
    p.tremor_px = 0.3; p.overshoot_chance = 0.05; p.overshoot_min_px = 2.0; p.overshoot_max_px = 6.0;
    p.undershoot_chance = 0.45; p.undershoot_max = 0.05;
    p.hook_chance = 0.35; p.hook_min_px = 1.0; p.hook_max_px = 4.0;
    p.click_pause_min = 0.08; p.click_pause_max = 0.22; p.click_gap_min = 0.07; p.click_gap_max = 0.14;
    p.scroll_tick = 0.07; p.scroll_burst = 3.0; p.scroll_pause = 0.3; return p;
}
inline Profile fast() {
    Profile p; p.fitts_a = 0.05; p.fitts_b = 0.14; p.arc_strength = 0.07; p.wobble = 0.015;
    p.peak_velocity_at = 0.38; p.overshoot_chance = 0.4; p.overshoot_min_px = 5.0;
    p.overshoot_max_px = 16.0; p.undershoot_chance = 0.2;
    p.hook_chance = 0.5; p.hook_min_px = 2.0; p.hook_max_px = 6.0;
    p.click_pause_min = 0.01; p.click_pause_max = 0.06; p.click_hold_min = 0.05; p.click_hold_max = 0.09;
    p.click_gap_min = 0.03; p.click_gap_max = 0.07; p.scroll_tick = 0.025; p.scroll_burst = 8.0; p.scroll_pause = 0.15;
    return p;
}
inline Profile lazy() {
    Profile p; p.fitts_a = 0.25; p.fitts_b = 0.24; p.arc_strength = 0.18; p.wobble = 0.04;
    p.tremor_px = 0.9; p.overshoot_chance = 0.1; p.undershoot_chance = 0.35;
    p.hook_chance = 0.7; p.settle_time = 0.08;
    p.click_pause_min = 0.1; p.click_pause_max = 0.3; p.click_hold_min = 0.08; p.click_hold_max = 0.17;
    p.click_gap_min = 0.08; p.click_gap_max = 0.16; p.scroll_tick = 0.06; p.scroll_burst = 4.0; p.scroll_pause = 0.35;
    return p;
}
inline Profile robotic() {
    Profile p; p.duration_jitter = 0; p.timing_jitter = 0; p.arc_strength = 0; p.wobble = 0;
    p.tremor_px = 0; p.peak_velocity_at = 0.5; p.overshoot_chance = 0; p.undershoot_chance = 0;
    p.hook_chance = 0; p.click_pause_min = p.click_pause_max = 0; p.click_hold_min = p.click_hold_max = 0.07;
    p.click_gap_min = p.click_gap_max = 0.07; p.scroll_jitter = 0; return p;
}
}  // namespace profiles

struct Vec2 { double x, y; };
struct Point { double x, y, t; };
struct ScrollStep { int amount; double t; };  // 120 = um "clique" da rodinha; > 0 sobe

// ---------------------------------------------------------------- Path (SPEC §3)
namespace detail {
inline double min_jerk(double w) { return w * w * w * (10.0 + w * (-15.0 + 6.0 * w)); }

inline std::vector<double> sample_times(double dur, Rng& rng, const Profile& p) {
    int n = (std::max)(2, static_cast<int>(std::ceil(dur * p.sample_rate)));
    double dt = 1.0 / p.sample_rate;
    std::vector<double> ts{0.0};
    double acc = 0.0;
    for (int i = 0; i < n; ++i) {
        acc += dt * (1.0 + rng.uniform(-p.timing_jitter, p.timing_jitter));
        ts.push_back(acc);
    }
    double k = dur / acc;
    for (double& t : ts) t *= k;
    return ts;
}

// Expoente que leva o pico de velocidade para peak_velocity_at.
inline double warp(const Profile& p) {
    return std::log(0.5) / std::log((std::min)(0.95, (std::max)(0.05, p.peak_velocity_at)));
}

inline double hook_size(double dist, Rng& rng, const Profile& p) {
    // Duas chamadas separadas: em C++ a ordem dos operandos de `*` não é definida.
    double hs = rng.sign();
    double hm = rng.uniform(p.hook_min_px, p.hook_max_px);
    return hs * hm * (std::min)(1.0, dist / 150.0);
}

inline std::vector<Point> segment(Vec2 a, Vec2 b, double dur, Rng& rng, const Profile& p,
                                  bool allow_hook, double scale, double t0) {
    double dx = b.x - a.x, dy = b.y - a.y;
    double dist = std::hypot(dx, dy);
    if (dist < 0.5) return {{a.x, a.y, t0}, {b.x, b.y, t0 + dur}};
    double ux = dx / dist, uy = dy / dist, px = -uy, py = ux;

    double sgn = rng.sign();
    double sgn2 = rng.chance(p.arc_same_side) ? sgn : -sgn;
    double arc = p.arc_strength * dist * scale;
    double off1 = sgn * arc * rng.uniform(0.3, 1.0);
    double off2 = sgn2 * arc * rng.uniform(0.3, 1.0);
    double k1 = rng.uniform(0.2, 0.4), k2 = rng.uniform(0.6, 0.8);
    double c1x = a.x + dx * k1 + px * off1, c1y = a.y + dy * k1 + py * off1;
    double c2x = a.x + dx * k2 + px * off2, c2y = a.y + dy * k2 + py * off2;

    Noise1D n_wob(rng), n_tx(rng), n_ty(rng);
    double wob = (std::min)(p.wobble * dist, p.wobble_max_px) * scale;

    double hook = 0.0;
    if (allow_hook && rng.chance(p.hook_chance)) hook = hook_size(dist, rng, p);

    const std::vector<double> ts = sample_times(dur, rng, p);
    int n = static_cast<int>(ts.size()) - 1;
    double expo = warp(p);
    double hf = p.hook_fraction;

    std::vector<Point> out;
    out.reserve(ts.size());
    for (int i = 0; i <= n; ++i) {
        double t = ts[i];
        if (i == 0) { out.push_back({a.x, a.y, t0}); continue; }
        if (i == n) { out.push_back({b.x, b.y, t0 + dur}); break; }
        double s = min_jerk(std::pow(t / dur, expo));
        double m = 1.0 - s;
        double bez_x = m * m * m * a.x + 3 * m * m * s * c1x + 3 * m * s * s * c2x + s * s * s * b.x;
        double bez_y = m * m * m * a.y + 3 * m * m * s * c1y + 3 * m * s * s * c2y + s * s * s * b.y;
        double off = wob * std::sin(kPi * s) * n_wob(s * p.wobble_frequency);
        if (hook != 0.0 && s > 1.0 - hf) {
            double q = (s - (1.0 - hf)) / hf;
            off += hook * 4.0 * q * (1.0 - q);
        }
        double tf = p.tremor_px * (1.0 - std::pow(s, 8));
        out.push_back({bez_x + px * off + tf * n_tx(t * 12.0),
                       bez_y + py * off + tf * n_ty(t * 12.0), t0 + t});
    }
    return out;
}

inline double dist(Vec2 a, Vec2 b) { return std::hypot(b.x - a.x, b.y - a.y); }

// Sai de 0 com inclinação `slope`, chega no máximo a `limit` e volta a 0 em até `d`.
inline double bump(double x, double slope, double limit, double d) {
    double reach = d;
    if (std::fabs(slope) * d * 4.0 > limit * 27.0) reach = limit * 27.0 / (4.0 * std::fabs(slope));
    if (x >= reach) return 0.0;
    double k = 1.0 - x / reach;
    return slope * x * k * k;
}

// Curva única que passa por todos os `knots`: acelera uma vez, freia uma vez e só reduz
// nas viradas (SPEC §3.4). Fica dentro de uma faixa de largura target_width.
inline std::vector<Point> through(const std::vector<Vec2>& knots, double dur, Rng& rng, const Profile& p,
                                  bool allow_hook) {
    const size_t legs = knots.size() - 1, last = legs - 1;
    std::vector<double> len(legs), at{0.0};  // tamanho de cada trecho e distância até cada ponto
    std::vector<Vec2> dir(legs), vel(legs + 1);
    for (size_t i = 0; i < legs; ++i) {
        len[i] = dist(knots[i], knots[i + 1]);
        dir[i] = {(knots[i + 1].x - knots[i].x) / len[i], (knots[i + 1].y - knots[i].y) / len[i]};
        at.push_back(at.back() + len[i]);
    }
    const double total = at.back();

    // Velocidade em cada ponto: 1 = segue reto sem frear; 0 = volta por onde veio.
    vel[0] = dir[0];
    vel[legs] = dir[last];
    for (size_t i = 1; i < legs; ++i) {
        const Vec2 a = dir[i - 1], b = dir[i];
        double g = 0.5 * (1.0 + a.x * b.x + a.y * b.y) / (len[i - 1] + len[i]);
        vel[i] = {g * (a.x * len[i] + b.x * len[i - 1]), g * (a.y * len[i] + b.y * len[i - 1])};
    }

    // Desvio lateral de cada trecho, limitado pelo alvo: some nos pontos de passagem.
    std::vector<double> arc(legs), wob(legs);
    for (size_t i = 0; i < legs; ++i) {
        double side = rng.sign();
        double size = rng.uniform(0.3, 1.0);
        arc[i] = side * size * (std::min)(0.5 * p.arc_strength * len[i], p.target_width / 6.0);
        wob[i] = (std::min)({p.wobble * len[i], p.wobble_max_px, p.target_width / 12.0});
    }
    Noise1D n_wob(rng), n_tx(rng), n_ty(rng);
    double hook = 0.0;
    if (allow_hook && rng.chance(p.hook_chance)) {
        hook = std::clamp(hook_size(len[last], rng, p), -0.25 * p.target_width, 0.25 * p.target_width);
    }

    std::vector<double> ts = sample_times(dur, rng, p);
    const size_t n = ts.size() - 1;
    const double expo = warp(p), hf = p.hook_fraction;

    // A amostra mais próxima de cada ponto de passagem cai exatamente nele.
    const std::vector<double> raw = ts;
    size_t k = 1, used = 0;
    for (size_t j = 1; j < legs; ++j) {
        double lo = 0.0, hi = 1.0;
        for (int it = 0; it < 60; ++it) {
            double mid = 0.5 * (lo + hi);
            if (min_jerk(mid) * total < at[j]) lo = mid; else hi = mid;
        }
        double t = dur * std::pow(hi, 1.0 / expo);
        while (k + 1 < n && std::fabs(raw[k + 1] - t) < std::fabs(raw[k] - t)) ++k;
        if (k > used) { ts[k] = t; used = k; }
    }

    std::vector<Point> out;
    out.reserve(ts.size());
    out.push_back({knots[0].x, knots[0].y, 0.0});
    size_t i = 0;
    for (size_t idx = 1; idx < n; ++idx) {
        const double t = ts[idx];
        double s = min_jerk(std::pow(t / dur, expo));
        while (i < last && s * total > at[i + 1]) ++i;
        double q = (s * total - at[i]) / len[i], r = 1.0 - q;
        const double d = len[i];
        const Vec2 u = dir[i], v0 = vel[i], v1 = vel[i + 1];
        double go = d * (q * q * (3.0 - 2.0 * q) + q * r * r * (v0.x * u.x + v0.y * u.y) -
                         q * q * r * (v1.x * u.x + v1.y * u.y));
        double off = 16.0 * q * q * r * r *
                     (arc[i] + wob[i] * n_wob((static_cast<double>(i) + q) * p.wobble_frequency));
        off += bump(q * d, v0.y * u.x - v0.x * u.y, p.target_width / 8.0, d);  // abertura das viradas
        off -= bump(r * d, v1.y * u.x - v1.x * u.y, p.target_width / 8.0, d);
        if (hook != 0.0 && i == last && q > 1.0 - hf) {
            double z = (q - (1.0 - hf)) / hf;
            off += hook * 4.0 * z * (1.0 - z);
        }
        double tf = p.tremor_px * (1.0 - std::pow(s, 8));
        out.push_back({knots[i].x + u.x * go - u.y * off + tf * n_tx(t * 12.0),
                       knots[i].y + u.y * go + u.x * off + tf * n_ty(t * 12.0), t});
    }
    out.push_back({knots[legs].x, knots[legs].y, dur});
    return out;
}
}  // namespace detail

inline uint64_t random_seed() {
    std::random_device rd;
    return (static_cast<uint64_t>(rd()) << 32) ^ rd();
}

inline void validate_profile(const Profile& p) {
    for (double v : {p.fitts_a, p.fitts_b, p.target_width, p.duration_jitter, p.min_duration,
                     p.max_duration, p.sample_rate, p.timing_jitter, p.speed, p.arc_strength,
                     p.arc_same_side, p.wobble, p.wobble_max_px, p.wobble_frequency, p.tremor_px,
                     p.peak_velocity_at, p.overshoot_chance, p.overshoot_min_px, p.overshoot_max_px,
                     p.overshoot_min_distance, p.hook_chance, p.hook_min_px, p.hook_max_px,
                     p.hook_fraction, p.settle_time, p.undershoot_chance, p.undershoot_min,
                     p.undershoot_max, p.end_spread, p.click_pause_min, p.click_pause_max,
                     p.click_hold_min, p.click_hold_max, p.speed_straightness, p.duration,
                     p.click_gap_min, p.click_gap_max, p.scroll_step, p.scroll_tick, p.scroll_burst,
                     p.scroll_pause, p.scroll_jitter}) {
        if (!std::isfinite(v)) throw std::invalid_argument("todo campo do perfil deve ser finito");
    }
    if (p.speed <= 0.0) throw std::invalid_argument("speed deve ser > 0");
    if (p.sample_rate <= 0.0) throw std::invalid_argument("sample_rate deve ser > 0");
    if (p.target_width <= 0.0) throw std::invalid_argument("target_width deve ser > 0");
    if (p.min_duration <= 0.0 || p.max_duration < p.min_duration) {
        throw std::invalid_argument("min_duration deve ser > 0 e <= max_duration");
    }
    if (p.timing_jitter < 0.0 || p.timing_jitter >= 1.0) {
        throw std::invalid_argument("timing_jitter deve estar em [0, 1)");
    }
    if (p.undershoot_min < 0.0 || p.undershoot_max < p.undershoot_min || p.undershoot_max >= 1.0) {
        throw std::invalid_argument("undershoot_min e undershoot_max devem estar em [0, 1), nessa ordem");
    }
    if (p.speed_straightness < 0.0) throw std::invalid_argument("speed_straightness nao pode ser negativo");
    if (p.end_spread < 0.0 || p.end_spread > 1.0) {
        throw std::invalid_argument("end_spread deve estar em [0, 1]");
    }
    if (p.click_pause_min < 0.0 || p.click_pause_max < 0.0 || p.click_hold_min < 0.0 || p.click_hold_max < 0.0 ||
        p.click_gap_min < 0.0 || p.click_gap_max < 0.0) {
        throw std::invalid_argument("os tempos de clique nao podem ser negativos");
    }
    if (p.duration < 0.0) throw std::invalid_argument("duration nao pode ser negativo (0 = calcula sozinho)");
    if (p.scroll_step < 1.0) throw std::invalid_argument("scroll_step deve ser >= 1");
    if (p.scroll_tick < 0.0 || p.scroll_burst < 0.0 || p.scroll_pause < 0.0) {
        throw std::invalid_argument("scroll_tick, scroll_burst e scroll_pause nao podem ser negativos");
    }
    if (p.scroll_jitter < 0.0 || p.scroll_jitter >= 1.0) {
        throw std::invalid_argument("scroll_jitter deve estar em [0, 1)");
    }
}

namespace detail {
// Soma o 2º sub-movimento ao 1º no trecho em que se sobrepõem: vira curva, não quina.
inline std::vector<Point> blend(const std::vector<Point>& first, const std::vector<Point>& second, double min_gap) {
    const Point aim = first.back();
    std::vector<Point> out;
    out.reserve(first.size() + second.size());
    size_t j = 0;
    for (const Point& p : first) {
        if (p.t <= second.front().t) { out.push_back(p); continue; }
        while (j + 2 < second.size() && second[j + 1].t < p.t) ++j;
        const Point &a = second[j], &b = second[j + 1];
        double k = (p.t - a.t) / (b.t - a.t);
        out.push_back({p.x + (a.x + (b.x - a.x) * k - aim.x), p.y + (a.y + (b.y - a.y) * k - aim.y), p.t});
    }
    for (size_t i = 0; i + 1 < second.size(); ++i) {
        if (second[i].t > aim.t + min_gap) out.push_back(second[i]);
    }
    out.push_back(second.back());
    return out;
}

// Rápido sai mais reto e limpo; devagar, com mais ondulação e tremor (SPEC §3.0).
inline Profile shape_for_speed(Profile p) {
    if (p.speed == 1.0 || p.speed_straightness == 0.0) return p;
    double g = (std::min)(2.0, std::pow(p.speed, -p.speed_straightness));
    double calm = (std::min)(1.0, g), slow = (std::max)(1.0, g);
    p.arc_strength *= calm; p.hook_min_px *= calm; p.hook_max_px *= calm;
    p.wobble *= g; p.wobble_max_px *= g; p.wobble_frequency *= slow;
    p.tremor_px *= slow;
    return p;
}

// Tira os pontos de passagem colados no fim: quem vale é o ponto final.
inline void trim_near_end(std::vector<Vec2>& way, Vec2 end) {
    while (way.size() > 1 && dist(way.back(), end) < 0.5) way.pop_back();
}
}  // namespace detail

// Passa por vários pontos sem parar em nenhum: points.front() é a partida e points.back(), a
// chegada. O cursor passa em cima de cada ponto, só reduz nas viradas e fica dentro de uma faixa
// de largura target_width.
inline std::vector<Point> generate_path_through(const std::vector<Vec2>& points, const Profile& profile, uint64_t seed) {
    validate_profile(profile);
    Profile p = profile;
    if (points.size() < 2) throw std::invalid_argument("sao precisos pelo menos dois pontos: partida e chegada");
    for (const Vec2& q : points) {
        if (!std::isfinite(q.x) || !std::isfinite(q.y)) throw std::invalid_argument("todos os pontos devem ser finitos");
    }

    Vec2 end = points.back();
    std::vector<Vec2> way{points.front()};  // partida + pontos de passagem, sem repetidos
    for (size_t i = 1; i + 1 < points.size(); ++i) {
        if (detail::dist(way.back(), points[i]) >= 0.5) way.push_back(points[i]);
    }
    detail::trim_near_end(way, end);
    if (detail::dist(way.back(), end) < 0.5) return {{end.x, end.y, 0.0}};
    Rng rng(seed);

    if (p.end_spread > 0.0) {
        double r = p.end_spread * p.target_width * 0.5;
        double ox = 0.0, oy = 0.0;
        for (int i = 0; i < 3; ++i) ox += rng.uniform(-1.0, 1.0);
        for (int i = 0; i < 3; ++i) oy += rng.uniform(-1.0, 1.0);
        end.x += r * ox / 3.0;
        end.y += r * oy / 3.0;
        detail::trim_near_end(way, end);
        if (detail::dist(way.back(), end) < 0.5) return {{end.x, end.y, 0.0}};
    }
    const double dist = detail::dist(way.back(), end);  // último trecho: é dele que saem o erro e a correção
    const double ux = (end.x - way.back().x) / dist, uy = (end.y - way.back().y) / dist;

    // Lei de Fitts no comprimento todo, mais um custo por virada (0 = reto, 1 = meia-volta).
    std::vector<Vec2> knots = way;
    knots.push_back(end);
    double length = 0.0, turns = 0.0, bits = 0.0;
    for (size_t i = 1; i < knots.size(); ++i) {
        double d1 = detail::dist(knots[i - 1], knots[i]);
        length += d1;
        if (i > 1) {
            const Vec2 a = knots[i - 2], b = knots[i - 1], c = knots[i];
            double d0 = detail::dist(a, b);
            double turn = 0.5 * (1.0 - ((b.x - a.x) * (c.x - b.x) + (b.y - a.y) * (c.y - b.y)) / (d0 * d1));
            turns += turn;
            bits += turn * std::log2((std::min)(d0, d1) / p.target_width + 1.0);
        }
    }
    bits += std::log2(length / p.target_width + 1.0);
    double longest = p.max_duration * (1.0 + turns);
    const double nominal = p.fitts_a + p.fitts_b * bits;
    if (p.duration > 0.0) {  // o tempo pedido diz a velocidade, e ela dá o formato
        p.speed = (std::min)(longest, (std::max)(p.min_duration, nominal)) / p.duration;
    }
    p = detail::shape_for_speed(p);

    double total = nominal * (1.0 + rng.uniform(-p.duration_jitter, p.duration_jitter)) / p.speed;
    total = (std::min)(longest, (std::max)(p.min_duration, total));
    if (p.duration > 0.0) total = p.duration;

    auto travel = [&](Vec2 aim, double dur, bool allow_hook) {
        if (way.size() == 1) return detail::segment(way[0], aim, dur, rng, p, allow_hook, 1.0, 0.0);
        knots.back() = aim;
        return detail::through(knots, dur, rng, p, allow_hook);
    };

    // Sub-movimento principal erra um pouco (passa ou para antes) e um curto corrige.
    double amt = 0.0;
    if (dist >= p.overshoot_min_distance) {
        if (rng.chance(p.overshoot_chance)) amt = rng.uniform(p.overshoot_min_px, p.overshoot_max_px);
        else if (rng.chance(p.undershoot_chance)) amt = -dist * rng.uniform(p.undershoot_min, p.undershoot_max);
    }

    std::vector<Point> pts;
    if (amt != 0.0) {
        double w = amt > 0.0 ? 0.5 : 0.25;  // quem para antes erra mais na distância que na direção
        double side = rng.uniform(-w, w) * amt;
        if (way.size() > 1) {  // com pontos de passagem, não sai da faixa do alvo
            side = std::clamp(side, -0.25 * p.target_width, 0.25 * p.target_width);
        }
        Vec2 aim{end.x + ux * amt - uy * side, end.y + uy * amt + ux * side};
        double extra = 0.06 / p.speed;
        if (p.duration > 0.0) {  // a correção sai de dentro do tempo pedido
            total -= (std::min)(extra, 0.25 * p.duration);
            longest = extra = p.duration;
        }
        const double main_dur = total * 0.85;
        double corr_dur = (std::min)(total * 0.15 + extra, longest - main_dur);
        pts = travel(aim, main_dur, false);
        double lap = (std::min)(corr_dur, main_dur) * 0.5;  // a correção começa antes de o 1º terminar
        auto corr = detail::segment(aim, end, corr_dur + lap, rng, p, true, 0.3, pts.back().t - lap);
        pts = detail::blend(pts, corr, 0.5 / p.sample_rate);
    } else {
        pts = travel(end, total, true);
    }

    if (p.settle_time > 0.0) {
        Noise1D n_x(rng), n_y(rng);
        int steps = static_cast<int>(std::ceil(p.settle_time * p.sample_rate));
        double t_end = pts.back().t;
        for (int i = 1; i <= steps; ++i) {
            double t = t_end + i / p.sample_rate;
            pts.push_back({end.x + p.tremor_px * n_x(t * 12.0), end.y + p.tremor_px * n_y(t * 12.0), t});
        }
        pts.push_back({end.x, end.y, t_end + (steps + 1) / p.sample_rate});
    }
    return pts;
}

inline std::vector<Point> generate_path_through(const std::vector<Vec2>& points, const Profile& p = {}) {
    return generate_path_through(points, p, random_seed());
}

inline std::vector<Point> generate_path(Vec2 start, Vec2 end, const Profile& p, uint64_t seed) {
    return generate_path_through({start, end}, p, seed);
}

inline std::vector<Point> generate_path(Vec2 start, Vec2 end, const Profile& p = {}) {
    return generate_path(start, end, p, random_seed());
}

// Atalho: sobrescreve o tamanho do alvo (px) e a velocidade sem montar um Profile.
inline std::vector<Point> generate_path(Vec2 start, Vec2 end, Profile p, uint64_t seed,
                                        double target_width, double speed = 1.0) {
    p.target_width = (std::max)(1.0, target_width);
    p.speed = speed;
    return generate_path(start, end, p, seed);
}

// Divide uma rolagem em toques da rodinha, como um dedo faz. amount: 120 = um "clique" da
// rodinha; positivo sobe, negativo desce. A soma é exata.
inline std::vector<ScrollStep> generate_scroll(int amount, const Profile& p, uint64_t seed) {
    validate_profile(p);
    Rng rng(seed);
    const int sign = amount > 0 ? 1 : -1;
    long long left = std::llabs(static_cast<long long>(amount));
    const long long step = std::llround(p.scroll_step);
    const double jit = p.scroll_jitter;
    std::vector<ScrollStep> out;
    double t = 0.0;
    long long pos = 0, size = 0;  // posição dentro da sequência atual e tamanho dela
    while (left > 0) {
        if (pos == size) {
            if (!out.empty()) t += p.scroll_pause * (1.0 + rng.uniform(-jit, jit)) / p.speed;
            size = (std::max)(1LL, std::llround(p.scroll_burst * (1.0 + rng.uniform(-jit, jit))));
            pos = 0;
        } else {  // o dedo é mais rápido no meio da sequência que nas pontas
            double z = 2.0 * static_cast<double>(pos) / static_cast<double>(size) - 1.0;
            t += p.scroll_tick * (1.0 + 0.6 * z * z) * (1.0 + rng.uniform(-jit, jit)) / p.speed;
        }
        out.push_back({sign * static_cast<int>((std::min)(step, left)), t});
        left -= step;
        ++pos;
    }
    if (p.duration > 0.0 && t > 0.0) for (ScrollStep& s : out) s.t = s.t * p.duration / t;
    return out;
}

// Sorteia um pixel dentro da caixa, mais perto do meio que das bordas.
inline Vec2 point_in_box(double left, double top, double width, double height, uint64_t seed) {
    if (!std::isfinite(left) || !std::isfinite(top) || !std::isfinite(width) || !std::isfinite(height) ||
        width <= 0.0 || height <= 0.0) {
        throw std::invalid_argument("caixa invalida: width e height devem ser > 0");
    }
    Rng rng(seed);
    double ox = 0.0, oy = 0.0;
    for (int i = 0; i < 3; ++i) ox += rng.uniform(-1.0, 1.0);
    for (int i = 0; i < 3; ++i) oy += rng.uniform(-1.0, 1.0);
    return {(std::max)(std::ceil(left), std::floor(left + width * (0.5 + 0.15 * ox))),
            (std::max)(std::ceil(top), std::floor(top + height * (0.5 + 0.15 * oy)))};
}

struct Delta { int dx, dy; double t; };

// Converte em deslocamentos RELATIVOS inteiros (raw input, RDP, VMs). A soma dos
// deltas leva exatamente ao destino arredondado; deltas (0,0) são omitidos.
inline std::vector<Delta> to_deltas(const std::vector<Point>& path) {
    std::vector<Delta> out;
    if (path.empty()) return out;
    long cx = std::lround(path[0].x), cy = std::lround(path[0].y);
    for (size_t i = 1; i < path.size(); ++i) {
        long nx = std::lround(path[i].x), ny = std::lround(path[i].y);
        if (nx != cx || ny != cy) {
            out.push_back({int(nx - cx), int(ny - cy), path[i].t});
            cx = nx; cy = ny;
        }
    }
    return out;
}

// ---------------------------------------------------------------- Tracker (SPEC §3.3)
class Tracker {
public:
    Tracker(Vec2 start, Profile p, uint64_t seed, double lead = 1.0, Vec2 initial_velocity = {0.0, 0.0})
        : profile(p), lead(lead), x(start.x), y(start.y),
          vx(initial_velocity.x), vy(initial_velocity.y),
          gx(start.x), gy(start.y),
          rx_(std::lround(start.x)), ry_(std::lround(start.y)),
          rng_(seed), n_wob_(rng_), n_tx_(rng_), n_ty_(rng_) {
        validate_profile(profile);
        double arc_s = rng_.sign();
        double arc_m = rng_.uniform(0.4, 1.0);
        arc_bias_ = arc_s * profile.arc_strength * arc_m;
        double ov_u = rng_.uniform(0.4, 1.0);
        zeta_ = 1.0 - 0.75 * profile.overshoot_chance * ov_u;
        double hook_s = rng_.sign();
        double hook_m = rng_.uniform(profile.hook_min_px, profile.hook_max_px) * profile.hook_chance;
        hook_px_ = hook_s * hook_m;
    }

    Tracker(Vec2 start = {0.0, 0.0}, Profile p = {}, double lead = 1.0, Vec2 initial_velocity = {0.0, 0.0})
        : Tracker(start, p, random_seed(), lead, initial_velocity) {}

    Vec2 predicted_target() const {
        double dist = std::hypot(gx - x, gy - y);
        double w = wn(dist);
        double lead_t = (std::min)(0.35, (std::max)(0.0, lead * (2.0 * zeta_ / w)));
        return {gx + vgx * lead_t, gy + vgy * lead_t};
    }

    Point step(Vec2 target, double dt = 0.0, Vec2 drift = {0.0, 0.0}) {
        double dt_val = (dt <= 0.0) ? (1.0 / profile.sample_rate) : dt;
        dx_drift_ += drift.x * dt_val;
        dy_drift_ += drift.y * dt_val;

        if (!has_target) {
            gx = target.x; gy = target.y;
            has_target = true;
        } else {
            double shift = std::hypot(target.x - gx, target.y - gy);
            double blend = (shift < 3.0) ? (shift / 3.0) * (shift / 3.0) : 1.0;
            double eff_tx = gx + (target.x - gx) * blend;
            double eff_ty = gy + (target.y - gy) * blend;
            double raw_vx = (eff_tx - gx) / dt_val;
            double raw_vy = (eff_ty - gy) / dt_val;
            double raw_spd = std::hypot(raw_vx, raw_vy);
            double max_v = 2500.0 * profile.speed;
            if (raw_spd > max_v) {
                double sc = max_v / raw_spd;
                raw_vx *= sc; raw_vy *= sc;
            }
            double alpha = dt_val / (0.04 + dt_val);
            vgx += alpha * (raw_vx - vgx);
            vgy += alpha * (raw_vy - vgy);
            gx = eff_tx; gy = eff_ty;
        }

        int k = (std::max)(1, static_cast<int>(std::ceil(dt_val * profile.sample_rate - 1e-9)));
        double h = dt_val / k;

        for (int i = 0; i < k; ++i) {
            t += h;
            double dx = gx - x, dy = gy - y;
            double dist = std::hypot(dx, dy);
            double w = wn(dist);
            double lead_t = (std::min)(0.35, (std::max)(0.0, lead * (2.0 * zeta_ / w)));

            double spd = std::hypot(vx, vy);
            double ux = 1.0, uy = 0.0;
            if (spd > 1.0) { ux = vx / spd; uy = vy / spd; }
            else if (dist > 1e-6) { ux = dx / dist; uy = dy / dist; }
            double px = -uy, py = ux;

            double q = (std::min)(1.0, dist / (profile.target_width * 3.0));
            double hook_off = hook_px_ * 4.0 * q * (1.0 - q);
            double aim_x = gx + vgx * lead_t + px * hook_off;
            double aim_y = gy + vgy * lead_t + py * hook_off;

            double wn_damp = w * (1.0 - 0.50 * profile.overshoot_chance * (1.0 - q));
            double ax = (w * w) * (aim_x - x) - 2.0 * zeta_ * wn_damp * vx;
            double ay = (w * w) * (aim_y - y) - 2.0 * zeta_ * wn_damp * vy;

            double wf = profile.wobble_frequency;
            double lat = w * spd * q * (
                arc_bias_ + profile.wobble * 3.0 * n_wob_(t * wf)
            );
            double lon = w * spd * q * (profile.wobble * 1.5 * n_tx_(t * wf + 17.0));
            vx += (ax + px * lat + ux * lon) * h;
            vy += (ay + py * lat + uy * lon) * h;
            x += vx * h;
            y += vy * h;
        }

        double spd = std::hypot(vx, vy);
        double dist = std::hypot(gx - x, gy - y);
        double v_targ = std::hypot(vgx, vgy);
        double drift_spd = std::hypot(drift.x, drift.y);
        if (dist < 0.5 && spd < 5.0 && v_targ < 5.0 && drift_spd == 0.0) {
            x = gx; y = gy; vx = 0.0; vy = 0.0;
            return {gx + dx_drift_, gy + dy_drift_, t};
        }
        double dist_fade = (std::min)(1.0, dist / (std::max)(1.0, profile.target_width * 0.5));
        double act = (std::min)(1.0, (spd * dist_fade + drift_spd * 0.5) / 80.0);
        double tf_trem = profile.tremor_px * act;

        double drift_ox = dx_drift_, drift_oy = dy_drift_;
        double ddist = std::hypot(drift_ox, drift_oy);
        if (ddist > 1e-6 && drift_spd > 0.0) {
            double dux = drift.x / drift_spd, duy = drift.y / drift_spd;
            double dpx = -duy, dpy = dux;
            double ramp = (std::min)(1.0, ddist / 30.0);
            double wf = profile.wobble_frequency;
            double lat_off = ramp * profile.wobble * 220.0 * n_wob_(t * wf * 1.2);
            double lon_off = ramp * profile.wobble * 110.0 * n_tx_(t * wf + 17.0);
            drift_ox += dpx * lat_off + dux * lon_off;
            drift_oy += dpy * lat_off + duy * lon_off;
        }

        return {x + drift_ox + tf_trem * n_tx_(t * 12.0),
                y + drift_oy + tf_trem * n_ty_(t * 12.0), t};
    }

    Delta step_delta(Vec2 target, double dt = 0.0, Vec2 drift = {0.0, 0.0}) {
        Point pt = step(target, dt, drift);
        long nx = std::lround(pt.x), ny = std::lround(pt.y);
        int dx = static_cast<int>(nx - rx_), dy = static_cast<int>(ny - ry_);
        rx_ = nx; ry_ = ny;
        return {dx, dy, pt.t};
    }

    Delta step_by(Vec2 offset, double dt = 0.0, Vec2 drift = {0.0, 0.0}) {
        return step_delta({x + offset.x, y + offset.y}, dt, drift);
    }

    bool settled(double tol_px = 1.0, double tol_vel = 15.0) const {
        return has_target
            && std::hypot(gx - x, gy - y) <= tol_px
            && std::hypot(vx, vy) <= tol_vel
            && std::hypot(vgx, vgy) <= tol_vel;
    }

    Profile profile;
    double lead = 1.0;
    double x = 0.0, y = 0.0, vx = 0.0, vy = 0.0;
    double gx = 0.0, gy = 0.0, vgx = 0.0, vgy = 0.0;
    double t = 0.0;
    bool has_target = false;

private:
    double wn(double dist) const {
        double tf = profile.fitts_a + profile.fitts_b * std::log2(dist / profile.target_width + 1.0);
        tf = (std::min)(profile.max_duration, (std::max)(profile.min_duration, tf / profile.speed));
        return 5.8 / tf;
    }

    long rx_ = 0, ry_ = 0;
    double dx_drift_ = 0.0, dy_drift_ = 0.0;
    Rng rng_;
    Noise1D n_wob_, n_tx_, n_ty_;
    double arc_bias_ = 0.0, zeta_ = 1.0, hook_px_ = 0.0;
};

// Mede a velocidade instantânea e o ritmo médio (`speed`) da mão do usuário.
class HandMonitor {
public:
    explicit HandMonitor(double reference_px_per_sec = 1200.0)
        : ref_spd_((std::max)(1.0, reference_px_per_sec)), avg_spd_(ref_spd_) {}

    void observe_delta(double dx, double dy, double dt) {
        if (dt <= 0.0) return;
        double inst_vx = dx / dt, inst_vy = dy / dt;
        double alpha = dt / (0.03 + dt);
        vx += alpha * (inst_vx - vx);
        vy += alpha * (inst_vy - vy);
        double spd = std::hypot(vx, vy);
        if (spd > 80.0) avg_spd_ += 0.15 * (spd - avg_spd_);
    }

    void observe_position(Vec2 pos, double dt) {
        if (has_last_) observe_delta(pos.x - last_.x, pos.y - last_.y, dt);
        last_ = pos;
        has_last_ = true;
    }

    Vec2 velocity() const { return {vx, vy}; }

    double speed_multiplier(double min_speed = 0.5, double max_speed = 3.0) const {
        return (std::min)(max_speed, (std::max)(min_speed, avg_spd_ / ref_spd_));
    }

    double vx = 0.0, vy = 0.0;

private:
    double ref_spd_, avg_spd_;
    Vec2 last_{0.0, 0.0};
    bool has_last_ = false;
};

// Espera híbrida de alta precisão (evita o quantum de 15.6 ms do sleep padrão do Windows).
// No macOS o sleep pode acordar ~10 ms atrasado; por isso a margem maior.
#ifdef __APPLE__
inline constexpr std::chrono::milliseconds kSleepMargin{16};
#else
inline constexpr std::chrono::milliseconds kSleepMargin{2};
#endif
inline void precise_sleep_until(std::chrono::steady_clock::time_point due) {
    using clock = std::chrono::steady_clock;
    auto now = clock::now();
    if (due <= now) return;
    auto rem = due - now;
    if (rem > kSleepMargin) {
        std::this_thread::sleep_for(rem - kSleepMargin);
    }
    while (clock::now() < due) {
        std::this_thread::yield();
    }
}

// Lançada quando Mouse::stop() interrompe a ação em andamento.
struct MovementStopped : std::runtime_error {
    MovementStopped() : std::runtime_error("movimento interrompido por stop()") {}
};
using StopFn = std::function<bool()>;

// Espera até `due`; se stopped() virar true no meio, lança MovementStopped.
inline void wait_until(std::chrono::steady_clock::time_point due, const StopFn& stopped = {}) {
    using clock = std::chrono::steady_clock;
    const auto slice = std::chrono::milliseconds(30);
    while (stopped) {
        if (stopped()) throw MovementStopped();
        auto now = clock::now();
        if (due - now <= slice) break;
        precise_sleep_until(now + slice);
    }
    precise_sleep_until(due);
}

inline void precise_sleep(double seconds, const StopFn& stopped = {}) {
    if (seconds <= 0.0) return;
    using clock = std::chrono::steady_clock;
    wait_until(clock::now() + std::chrono::duration_cast<clock::duration>(std::chrono::duration<double>(seconds)),
               stopped);
}

// ---------------------------------------------------------------- Playback
using MoveFn = std::function<void(int x, int y)>;

// Reproduz a trajetória em tempo real chamando `move` (bloqueante). `stopped` é consultada a
// cada ponto; true interrompe com MovementStopped.
inline void play(const std::vector<Point>& path, const MoveFn& move, const StopFn& stopped = {}) {
    using clock = std::chrono::steady_clock;
    auto t0 = clock::now();
    int lx = INT32_MIN, ly = INT32_MIN;
    for (const auto& pt : path) {
        auto due = t0 + std::chrono::duration_cast<clock::duration>(std::chrono::duration<double>(pt.t));
        wait_until(due, stopped);
        int x = static_cast<int>(std::lround(pt.x)), y = static_cast<int>(std::lround(pt.y));
        if (x != lx || y != ly) { move(x, y); lx = x; ly = y; }
    }
}

// Reproduz em tempo real enviando deslocamentos relativos via `move_rel` (bloqueante).
inline void play_relative(const std::vector<Point>& path, const MoveFn& move_rel, const StopFn& stopped = {}) {
    using clock = std::chrono::steady_clock;
    auto t0 = clock::now();
    for (const auto& d : to_deltas(path)) {
        wait_until(t0 + std::chrono::duration_cast<clock::duration>(std::chrono::duration<double>(d.t)), stopped);
        move_rel(d.dx, d.dy);
    }
}

// ---------------------------------------------------------------- Backend
enum class Button { left, right, middle };

// Como o Mouse mexe no cursor. No Windows já vem pronto (win32_backend); em outros sistemas,
// engines e bibliotecas, preencha com as suas funções. Só `move` (ou `move_relative`, no modo
// relativo) é obrigatória; sem `position`, vale o último ponto enviado, a partir de (0, 0).
struct Backend {
    std::function<void(int x, int y)> move;
    std::function<Vec2()> position;
    std::function<void(Button)> press, release;
    std::function<void(int dx, int dy)> scroll;  // dy > 0 sobe, dx > 0 vai para a direita; 120 = um "clique"
    std::function<void(int dx, int dy)> move_relative;
};
}  // namespace mousenoise

#if defined(_WIN32) && !defined(MOUSENOISE_NO_WIN32)
#define MOUSENOISE_HAS_WIN32 1
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#ifdef _MSC_VER
#pragma comment(lib, "user32.lib")
#endif

namespace mousenoise {
namespace detail {
inline void send_input(DWORD flag, int dx = 0, int dy = 0, DWORD data = 0) {
    INPUT in{};
    in.type = INPUT_MOUSE;
    in.mi.dx = dx;
    in.mi.dy = dy;
    in.mi.mouseData = data;
    in.mi.dwFlags = flag;
    SendInput(1, &in, sizeof(INPUT));
}
}  // namespace detail

// Mouse do Windows (SetCursorPos e SendInput).
inline Backend win32_backend() {
    SetProcessDPIAware();
    Backend b;
    b.move = [](int x, int y) { SetCursorPos(x, y); };
    b.position = [] { POINT p; GetCursorPos(&p); return Vec2{double(p.x), double(p.y)}; };
    b.press = [](Button k) {
        detail::send_input(k == Button::left ? MOUSEEVENTF_LEFTDOWN
                         : k == Button::right ? MOUSEEVENTF_RIGHTDOWN : MOUSEEVENTF_MIDDLEDOWN);
    };
    b.release = [](Button k) {
        detail::send_input(k == Button::left ? MOUSEEVENTF_LEFTUP
                         : k == Button::right ? MOUSEEVENTF_RIGHTUP : MOUSEEVENTF_MIDDLEUP);
    };
    b.scroll = [](int dx, int dy) {
        if (dy != 0) detail::send_input(MOUSEEVENTF_WHEEL, 0, 0, static_cast<DWORD>(dy));
        if (dx != 0) detail::send_input(MOUSEEVENTF_HWHEEL, 0, 0, static_cast<DWORD>(dx));
    };
    b.move_relative = [](int dx, int dy) { detail::send_input(MOUSEEVENTF_MOVE, dx, dy); };
    return b;
}
}  // namespace mousenoise
#endif

// ---------------------------------------------------------------- Mouse
namespace mousenoise {
class Mouse {
public:
#ifdef MOUSENOISE_HAS_WIN32
    // relative=true envia deslocamentos (SendInput MOUSEEVENTF_MOVE) em vez de
    // SetCursorPos — necessário em jogos com raw input, RDP e VMs.
    explicit Mouse(Profile profile = {}, bool relative = false) : Mouse(win32_backend(), profile, relative) {}
#endif
    // Qualquer sistema: você diz como mover, clicar e rolar.
    //   Backend b; b.move = [](int x, int y) { SDL_WarpMouseGlobal(x, y); }; Mouse mouse(b);
    explicit Mouse(Backend backend, Profile profile = {}, bool relative = false)
        : profile_(profile), relative_(relative), backend_(std::move(backend)) {
        validate_profile(profile);
        if (relative ? !backend_.move_relative : !backend_.move) {
            throw std::invalid_argument(relative ? "falta Backend::move_relative" : "falta Backend::move");
        }
    }

    // Troca o estilo base; vale a partir do próximo movimento.
    void set_profile(const Profile& p) { validate_profile(p); profile_ = p; }

    // Estilo temporário, válido até o objeto sair de escopo:
    //   { auto bloco = mouse.using_profile(profiles::precise()); mouse.click(300, 300); }
    class Scoped {
    public:
        Scoped(Mouse& m, const Profile& p) : mouse_(m), previous_(m.block_) { validate_profile(p); m.block_ = p; }
        ~Scoped() { mouse_.block_ = previous_; }
        Scoped(const Scoped&) = delete;
        Scoped& operator=(const Scoped&) = delete;
    private:
        Mouse& mouse_;
        std::optional<Profile> previous_;
    };
    [[nodiscard]] Scoped using_profile(const Profile& p) { return Scoped(*this, p); }

    Vec2 position() const { return backend_.position ? backend_.position() : last_; }

    // target_width: tamanho do elemento-alvo em px (<= 0 usa o do perfil).
    void move_to(int x, int y, double target_width = 0, double speed = 1.0) {
        run(generate_path(position(), {double(x), double(y)}, tuned(target_width, speed), random_seed()));
    }
    // Estilo só para este movimento.
    void move_to(int x, int y, const Profile& style) { Scoped s(*this, style); move_to(x, y); }
    void move_by(int dx, int dy, const Profile& style) { Scoped s(*this, style); move_by(dx, dy); }
    void drag_to(int x, int y, const Profile& style, Button b = Button::left) {
        Scoped s(*this, style); drag_to(x, y, 0, 1.0, b);
    }
    void click(int x, int y, const Profile& style, Button b = Button::left, int clicks = 1) {
        Scoped s(*this, style); click(x, y, 0, 1.0, b, clicks);
    }
    // Movimento relativo (ex.: alvo localizado a partir do centro do FOV).
    void move_by(int dx, int dy, double target_width = 0, double speed = 1.0) {
        auto path = generate_path({0, 0}, {double(dx), double(dy)}, tuned(target_width, speed), random_seed());
        if (!relative_) { Vec2 o = position(); for (auto& p : path) { p.x += o.x; p.y += o.y; } }
        run(path);
    }
    // Passa por todos os pontos sem parar em nenhum e termina no último.
    void move_through(const std::vector<Vec2>& points, double target_width = 0, double speed = 1.0) {
        if (points.empty()) throw std::invalid_argument("passe pelo menos um ponto");
        std::vector<Vec2> all{position()};
        all.insert(all.end(), points.begin(), points.end());
        run(generate_path_through(all, tuned(target_width, speed), random_seed()));
    }
    void move_through(const std::vector<Vec2>& points, const Profile& style) {
        Scoped s(*this, style); move_through(points);
    }

    // Aperta ao construir e solta ao destruir, inclusive se algo lançar exceção no meio.
    class Held {
    public:
        Held(const Mouse& m, Button b) : m_(m), b_(b) { m_.press(b); }
        ~Held() { m_.release(b_); }
        Held(const Held&) = delete;
        Held& operator=(const Held&) = delete;
    private:
        const Mouse& m_;
        Button b_;
    };
    // Botão apertado até o objeto sair de escopo:
    //   { auto botao = mouse.hold(); mouse.move_through({{300, 200}, {420, 260}}); }
    [[nodiscard]] Held hold(Button b = Button::left) { return Held(*this, b); }
    // Aperta e deixa apertado. Prefira hold(), que solta sozinho.
    void press(Button b = Button::left) const { if (backend_.press) backend_.press(b); }
    void release(Button b = Button::left) const { if (backend_.release) backend_.release(b); }

    // Arrasta da posição atual até (x, y) com o botão pressionado.
    void drag_to(int x, int y, double target_width = 0, double speed = 1.0, Button b = Button::left) {
        // Gera antes de apertar: parâmetro inválido lança exceção sem deixar o botão preso.
        auto path = generate_path(position(), {double(x), double(y)}, tuned(target_width, speed), random_seed());
        Action action(running_);
        Held held(*this, b);
        wait(style().click_hold_min, style().click_hold_max);
        run(path);
        wait(style().click_pause_min, style().click_pause_max);
    }
    // clicks: 2 = clique duplo, 3 = triplo.
    void click(int x, int y, double target_width = 0, double speed = 1.0, Button b = Button::left, int clicks = 1) {
        check_clicks(clicks);
        Action action(running_);
        move_to(x, y, target_width, speed);
        wait(style().click_pause_min, style().click_pause_max);
        click(b, clicks);
    }
    // Clica onde o cursor já está.
    void click(Button b = Button::left, int clicks = 1) {
        check_clicks(clicks);
        Action action(running_);
        for (int n = 0; n < clicks; ++n) {
            if (n > 0) wait(style().click_gap_min, style().click_gap_max);
            Held held(*this, b);
            wait(style().click_hold_min, style().click_hold_max);
        }
    }
    void double_click(int x, int y, double target_width = 0, double speed = 1.0, Button b = Button::left) {
        click(x, y, target_width, speed, b, 2);
    }
    void double_click(int x, int y, const Profile& style, Button b = Button::left) { click(x, y, style, b, 2); }
    void double_click(Button b = Button::left) { click(b, 2); }

    // Clica num elemento a partir da caixa dele. O ponto varia a cada clique, sempre dentro da
    // caixa, e o cuidado na chegada sai do tamanho dela.
    void click_box(double left, double top, double width, double height, Button b = Button::left, int clicks = 1) {
        Vec2 at = point_in_box(left, top, width, height, timing_.next_u64());
        Profile p = style();
        p.target_width = (std::max)(1.0, (std::min)(width, height));
        p.end_spread = 0.0;
        click(static_cast<int>(at.x), static_cast<int>(at.y), p, b, clicks);
    }
    void click_box(double left, double top, double width, double height, const Profile& style,
                   Button b = Button::left, int clicks = 1) {
        Scoped s(*this, style); click_box(left, top, width, height, b, clicks);
    }

    // Rola onde o cursor está: positivo sobe, negativo desce; 120 = um "clique" da rodinha.
    // Com horizontal=true, positivo vai para a direita.
    void scroll(int amount, bool horizontal = false) {
        using clock = std::chrono::steady_clock;
        if (!backend_.scroll) throw std::logic_error("falta Backend::scroll");
        auto steps = generate_scroll(amount, style(), timing_.next_u64());
        Action action(running_);
        auto t0 = clock::now();
        for (const ScrollStep& s : steps) {
            wait_until(t0 + std::chrono::duration_cast<clock::duration>(std::chrono::duration<double>(s.t)), stopped());
            if (horizontal) backend_.scroll(s.amount, 0); else backend_.scroll(0, s.amount);
        }
    }
    void scroll(int amount, const Profile& style, bool horizontal = false) {
        Scoped s(*this, style); scroll(amount, horizontal);
    }

    // Interrompe a ação em andamento; chame de outra thread. Quem chamou move_to, click,
    // drag_to, scroll... recebe MovementStopped: o clique que viria depois não acontece e o
    // botão é solto. Devolve false, sem efeito, se não houver nada em andamento.
    bool stop() {
        if (running_.busy == 0) return false;
        running_.stop = true;
        return true;
    }

    Tracker tracker(double target_width = 0, double speed = 1.0, double lead = 1.0) const {
        Vec2 start = relative_ ? Vec2{0.0, 0.0} : position();
        return Tracker(start, tuned(target_width, speed), random_seed(), lead);
    }

    // Segue um alvo móvel enquanto target_fn() retornar coordenadas.
    void follow(const std::function<std::optional<Vec2>()>& target_fn,
                double target_width = 0, double speed = 1.0, double lead = 1.0) const {
        using clock = std::chrono::steady_clock;
        Profile p = tuned(target_width, speed);
        Tracker tr(position(), p, random_seed(), lead);
        double dt_nom = 1.0 / p.sample_rate;
        auto t_prev = clock::now();
        int lx = INT32_MIN, ly = INT32_MIN;
        while (true) {
            auto target = target_fn();
            if (!target) break;
            auto now = clock::now();
            double dt = (std::max)(1e-4, std::chrono::duration<double>(now - t_prev).count());
            t_prev = now;
            if (relative_) {
                Delta d = tr.step_delta(*target, dt);
                if (d.dx != 0 || d.dy != 0) send_rel(d.dx, d.dy);
            } else {
                Point pt = tr.step(*target, dt);
                int x = static_cast<int>(std::lround(pt.x)), y = static_cast<int>(std::lround(pt.y));
                if (x != lx || y != ly) { send_abs(x, y); lx = x; ly = y; }
            }
            auto due = now + std::chrono::duration_cast<clock::duration>(std::chrono::duration<double>(dt_nom));
            std::this_thread::sleep_until(due);
        }
    }

    // Segue um alvo móvel cujo deslocamento (ox, oy) é relativo ao cursor.
    void follow_by(const std::function<std::optional<Vec2>()>& offset_fn,
                   double target_width = 0, double speed = 1.0, double lead = 1.0) const {
        using clock = std::chrono::steady_clock;
        Profile p = tuned(target_width, speed);
        Tracker tr({0.0, 0.0}, p, random_seed(), lead);
        double dt_nom = 1.0 / p.sample_rate;
        auto t_prev = clock::now();
        Vec2 o = relative_ ? Vec2{0.0, 0.0} : position();
        int lx = INT32_MIN, ly = INT32_MIN;
        while (true) {
            auto offset = offset_fn();
            if (!offset) break;
            auto now = clock::now();
            double dt = (std::max)(1e-4, std::chrono::duration<double>(now - t_prev).count());
            t_prev = now;
            if (relative_) {
                Delta d = tr.step_by(*offset, dt);
                if (d.dx != 0 || d.dy != 0) send_rel(d.dx, d.dy);
            } else {
                Point pt = tr.step({tr.x + offset->x, tr.y + offset->y}, dt);
                int x = static_cast<int>(std::lround(o.x + pt.x)), y = static_cast<int>(std::lround(o.y + pt.y));
                if (x != lx || y != ly) { send_abs(x, y); lx = x; ly = y; }
            }
            auto due = now + std::chrono::duration_cast<clock::duration>(std::chrono::duration<double>(dt_nom));
            std::this_thread::sleep_until(due);
        }
    }
    Profile profile_;

private:
    bool relative_;
    Backend backend_;
    mutable Vec2 last_{0.0, 0.0};  // último ponto enviado, para backends sem `position`
    std::optional<Profile> block_;  // estilo do bloco using_profile mais interno
    Rng timing_{random_seed()};     // tempos de clique

    // Ação em andamento, que stop() pode interromper. Uma cópia de Mouse começa parada.
    struct Running {
        std::atomic<int> busy{0};
        std::atomic<bool> stop{false};
        Running() = default;
        Running(const Running&) {}
        Running& operator=(const Running&) { return *this; }
    };
    struct Action {
        explicit Action(Running& r) : r_(r) { if (r_.busy == 0) r_.stop = false; ++r_.busy; }
        ~Action() { --r_.busy; }
        Action(const Action&) = delete;
        Action& operator=(const Action&) = delete;
        Running& r_;
    };
    mutable Running running_;

    const Profile& style() const { return block_ ? *block_ : profile_; }
    StopFn stopped() const { return [this] { return running_.stop.load(); }; }
    void wait(double min_s, double max_s) { precise_sleep(timing_.uniform(min_s, max_s), stopped()); }
    static void check_clicks(int clicks) { if (clicks < 1) throw std::invalid_argument("clicks deve ser >= 1"); }
    Profile tuned(double w, double speed) const {
        Profile p = style();
        if (w > 0) p.target_width = (std::max)(1.0, w);
        p.speed *= speed;
        if (p.duration > 0.0 && speed > 0.0) p.duration /= speed;  // acelera também o tempo fixado no estilo
        return p;
    }
    void run(const std::vector<Point>& path) const {
        Action action(running_);
        if (relative_) play_relative(path, [this](int dx, int dy) { send_rel(dx, dy); }, stopped());
        else play(path, [this](int x, int y) { send_abs(x, y); }, stopped());
    }
    void send_abs(int x, int y) const {
        last_ = {double(x), double(y)};
        backend_.move(x, y);
    }
    void send_rel(int dx, int dy) const {
        last_.x += dx;
        last_.y += dy;
        backend_.move_relative(dx, dy);
    }
};
}  // namespace mousenoise
