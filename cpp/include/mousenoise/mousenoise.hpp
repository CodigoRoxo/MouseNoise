// MouseNoise — movimento de mouse humanizado (C++17, header-only).
// Implementa SPEC.md. Mesma seed => mesma trajetória que a versão Python.
//
//   #include "mousenoise.hpp"
//   auto path = mousenoise::generate_path({100, 300}, {900, 250}, mousenoise::profiles::natural(), 42);
//   for (auto& p : path) { /* espere até p.t e mova para (p.x, p.y) */ }
//
// Para mover o mouse de verdade: mousenoise::Mouse (Windows nativo) ou
// mousenoise::play(path, callback) com qualquer API (X11, SDL, engine...).
#pragma once

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <functional>
#include <initializer_list>
#include <optional>
#include <random>
#include <stdexcept>
#include <thread>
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
};

namespace profiles {
inline Profile natural() { return {}; }
inline Profile precise() {
    Profile p; p.fitts_a = 0.12; p.fitts_b = 0.23; p.arc_strength = 0.06; p.wobble = 0.012;
    p.tremor_px = 0.3; p.overshoot_chance = 0.05; p.overshoot_min_px = 2.0; p.overshoot_max_px = 6.0;
    p.undershoot_chance = 0.45; p.undershoot_max = 0.05;
    p.hook_chance = 0.35; p.hook_min_px = 1.0; p.hook_max_px = 4.0;
    p.click_pause_min = 0.08; p.click_pause_max = 0.22; return p;
}
inline Profile fast() {
    Profile p; p.fitts_a = 0.05; p.fitts_b = 0.14; p.arc_strength = 0.07; p.wobble = 0.015;
    p.peak_velocity_at = 0.38; p.overshoot_chance = 0.4; p.overshoot_min_px = 5.0;
    p.overshoot_max_px = 16.0; p.undershoot_chance = 0.2;
    p.hook_chance = 0.5; p.hook_min_px = 2.0; p.hook_max_px = 6.0;
    p.click_pause_min = 0.01; p.click_pause_max = 0.06; p.click_hold_min = 0.05; p.click_hold_max = 0.09;
    return p;
}
inline Profile lazy() {
    Profile p; p.fitts_a = 0.25; p.fitts_b = 0.24; p.arc_strength = 0.18; p.wobble = 0.04;
    p.tremor_px = 0.9; p.overshoot_chance = 0.1; p.undershoot_chance = 0.35;
    p.hook_chance = 0.7; p.settle_time = 0.08;
    p.click_pause_min = 0.1; p.click_pause_max = 0.3; p.click_hold_min = 0.08; p.click_hold_max = 0.17;
    return p;
}
inline Profile robotic() {
    Profile p; p.duration_jitter = 0; p.timing_jitter = 0; p.arc_strength = 0; p.wobble = 0;
    p.tremor_px = 0; p.peak_velocity_at = 0.5; p.overshoot_chance = 0; p.undershoot_chance = 0;
    p.hook_chance = 0; p.click_pause_min = p.click_pause_max = 0; p.click_hold_min = p.click_hold_max = 0.07;
    return p;
}
}  // namespace profiles

struct Vec2 { double x, y; };
struct Point { double x, y, t; };

// ---------------------------------------------------------------- Path (SPEC §3)
namespace detail {
inline double min_jerk(double w) { return w * w * w * (10.0 + w * (-15.0 + 6.0 * w)); }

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
    if (allow_hook && rng.chance(p.hook_chance)) {
        // Duas chamadas separadas: em C++ a ordem dos operandos de `*` não é definida.
        double hs = rng.sign();
        double hm = rng.uniform(p.hook_min_px, p.hook_max_px);
        hook = hs * hm * (std::min)(1.0, dist / 150.0);
    }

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

    double peak = (std::min)(0.95, (std::max)(0.05, p.peak_velocity_at));
    double expo = std::log(0.5) / std::log(peak);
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
                     p.click_hold_min, p.click_hold_max, p.speed_straightness}) {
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
    if (p.click_pause_min < 0.0 || p.click_pause_max < 0.0 || p.click_hold_min < 0.0 || p.click_hold_max < 0.0) {
        throw std::invalid_argument("os tempos de clique nao podem ser negativos");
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
}  // namespace detail

inline std::vector<Point> generate_path(Vec2 start, Vec2 end, const Profile& profile, uint64_t seed) {
    validate_profile(profile);
    const Profile p = detail::shape_for_speed(profile);
    if (!std::isfinite(start.x) || !std::isfinite(start.y) || !std::isfinite(end.x) || !std::isfinite(end.y)) {
        throw std::invalid_argument("start e end devem ser finitos");
    }
    double dx = end.x - start.x, dy = end.y - start.y;
    double dist = std::hypot(dx, dy);
    if (dist < 0.5) return {{end.x, end.y, 0.0}};
    Rng rng(seed);

    if (p.end_spread > 0.0) {
        double r = p.end_spread * p.target_width * 0.5;
        double ox = 0.0, oy = 0.0;
        for (int i = 0; i < 3; ++i) ox += rng.uniform(-1.0, 1.0);
        for (int i = 0; i < 3; ++i) oy += rng.uniform(-1.0, 1.0);
        end.x += r * ox / 3.0;
        end.y += r * oy / 3.0;
        dx = end.x - start.x; dy = end.y - start.y;
        dist = std::hypot(dx, dy);
        if (dist < 0.5) return {{end.x, end.y, 0.0}};
    }
    double ux = dx / dist, uy = dy / dist;

    double duration = p.fitts_a + p.fitts_b * std::log2(dist / p.target_width + 1.0);
    duration *= 1.0 + rng.uniform(-p.duration_jitter, p.duration_jitter);
    duration /= p.speed;
    duration = (std::min)(p.max_duration, (std::max)(p.min_duration, duration));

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
        Vec2 aim{end.x + ux * amt - uy * side, end.y + uy * amt + ux * side};
        pts = detail::segment(start, aim, duration * 0.85, rng, p, false, 1.0, 0.0);
        double corr_dur = (std::min)(duration * 0.15 + 0.06 / p.speed, p.max_duration - duration * 0.85);
        double lap = (std::min)(corr_dur, duration * 0.85) * 0.5;  // a correção começa antes de o 1º terminar
        auto corr = detail::segment(aim, end, corr_dur + lap, rng, p, true, 0.3, pts.back().t - lap);
        pts = detail::blend(pts, corr, 0.5 / p.sample_rate);
    } else {
        pts = detail::segment(start, end, duration, rng, p, true, 1.0, 0.0);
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
inline void precise_sleep_until(std::chrono::steady_clock::time_point due) {
    using clock = std::chrono::steady_clock;
    auto now = clock::now();
    if (due <= now) return;
    auto rem = due - now;
    if (rem > std::chrono::milliseconds(2)) {
        std::this_thread::sleep_for(rem - std::chrono::milliseconds(2));
    }
    while (clock::now() < due) {
        std::this_thread::yield();
    }
}

inline void precise_sleep(double seconds) {
    if (seconds <= 0.0) return;
    using clock = std::chrono::steady_clock;
    precise_sleep_until(
        clock::now() + std::chrono::duration_cast<clock::duration>(std::chrono::duration<double>(seconds)));
}

// ---------------------------------------------------------------- Playback
using MoveFn = std::function<void(int x, int y)>;

// Reproduz a trajetória em tempo real chamando `move` (bloqueante).
inline void play(const std::vector<Point>& path, const MoveFn& move) {
    using clock = std::chrono::steady_clock;
    auto t0 = clock::now();
    int lx = INT32_MIN, ly = INT32_MIN;
    for (const auto& pt : path) {
        auto due = t0 + std::chrono::duration_cast<clock::duration>(std::chrono::duration<double>(pt.t));
        precise_sleep_until(due);
        int x = static_cast<int>(std::lround(pt.x)), y = static_cast<int>(std::lround(pt.y));
        if (x != lx || y != ly) { move(x, y); lx = x; ly = y; }
    }
}

// Reproduz em tempo real enviando deslocamentos relativos via `move_rel` (bloqueante).
inline void play_relative(const std::vector<Point>& path, const MoveFn& move_rel) {
    using clock = std::chrono::steady_clock;
    auto t0 = clock::now();
    for (const auto& d : to_deltas(path)) {
        precise_sleep_until(
            t0 + std::chrono::duration_cast<clock::duration>(std::chrono::duration<double>(d.t)));
        move_rel(d.dx, d.dy);
    }
}

}  // namespace mousenoise

// ---------------------------------------------------------------- Windows backend
#if defined(_WIN32) && !defined(MOUSENOISE_NO_WIN32)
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
enum class Button { left, right, middle };

class Mouse {
public:
    // relative=true envia deslocamentos (SendInput MOUSEEVENTF_MOVE) em vez de
    // SetCursorPos — necessário em jogos com raw input, RDP e VMs.
    explicit Mouse(Profile profile = {}, bool relative = false)
        : profile_(profile), relative_(relative) { validate_profile(profile); SetProcessDPIAware(); }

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

    Vec2 position() const { POINT p; GetCursorPos(&p); return {double(p.x), double(p.y)}; }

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
    void click(int x, int y, const Profile& style, Button b = Button::left) {
        Scoped s(*this, style); click(x, y, 0, 1.0, b);
    }
    // Movimento relativo (ex.: alvo localizado a partir do centro do FOV).
    void move_by(int dx, int dy, double target_width = 0, double speed = 1.0) {
        auto path = generate_path({0, 0}, {double(dx), double(dy)}, tuned(target_width, speed), random_seed());
        if (!relative_) { Vec2 o = position(); for (auto& p : path) { p.x += o.x; p.y += o.y; } }
        run(path);
    }
    // Arrasta da posição atual até (x, y) com o botão pressionado.
    void drag_to(int x, int y, double target_width = 0, double speed = 1.0, Button b = Button::left) {
        // Gera antes de apertar: parâmetro inválido lança exceção sem deixar o botão preso.
        auto path = generate_path(position(), {double(x), double(y)}, tuned(target_width, speed), random_seed());
        Held held(b);
        wait(style().click_hold_min, style().click_hold_max);
        run(path);
        wait(style().click_pause_min, style().click_pause_max);
    }
    void click(int x, int y, double target_width = 0, double speed = 1.0, Button b = Button::left) {
        move_to(x, y, target_width, speed);
        wait(style().click_pause_min, style().click_pause_max);
        click(b);
    }
    // Clica onde o cursor já está.
    void click(Button b = Button::left) {
        Held held(b);
        wait(style().click_hold_min, style().click_hold_max);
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
                if (x != lx || y != ly) { SetCursorPos(x, y); lx = x; ly = y; }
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
                if (x != lx || y != ly) { SetCursorPos(x, y); lx = x; ly = y; }
            }
            auto due = now + std::chrono::duration_cast<clock::duration>(std::chrono::duration<double>(dt_nom));
            std::this_thread::sleep_until(due);
        }
    }
    Profile profile_;

private:
    bool relative_;
    std::optional<Profile> block_;  // estilo do bloco using_profile mais interno
    Rng timing_{random_seed()};     // tempos de clique

    const Profile& style() const { return block_ ? *block_ : profile_; }
    void wait(double min_s, double max_s) { precise_sleep(timing_.uniform(min_s, max_s)); }
    Profile tuned(double w, double speed) const {
        Profile p = style();
        if (w > 0) p.target_width = (std::max)(1.0, w);
        p.speed *= speed;
        return p;
    }
    void run(const std::vector<Point>& path) const {
        if (relative_) play_relative(path, [](int dx, int dy) { send_rel(dx, dy); });
        else play(path, [](int x, int y) { SetCursorPos(x, y); });
    }
    static void send_rel(int dx, int dy) {
        INPUT in{}; in.type = INPUT_MOUSE; in.mi.dx = dx; in.mi.dy = dy;
        in.mi.dwFlags = MOUSEEVENTF_MOVE; SendInput(1, &in, sizeof(INPUT));
    }
    // Aperta ao construir e solta ao destruir, inclusive se algo lançar exceção no meio.
    struct Held {
        explicit Held(Button b) : b_(b) {
            button(b == Button::left ? MOUSEEVENTF_LEFTDOWN
                 : b == Button::right ? MOUSEEVENTF_RIGHTDOWN : MOUSEEVENTF_MIDDLEDOWN);
        }
        ~Held() {
            button(b_ == Button::left ? MOUSEEVENTF_LEFTUP
                 : b_ == Button::right ? MOUSEEVENTF_RIGHTUP : MOUSEEVENTF_MIDDLEUP);
        }
        Held(const Held&) = delete;
        Held& operator=(const Held&) = delete;
        Button b_;
    };
    static void button(DWORD flag) {
        INPUT in{}; in.type = INPUT_MOUSE; in.mi.dwFlags = flag; SendInput(1, &in, sizeof(INPUT));
    }
};
}  // namespace mousenoise
#endif
