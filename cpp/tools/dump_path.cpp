// Imprime uma trajetória como CSV. Usado pelo teste de paridade.
// uso: dump_path <perfil> <seed> <sx> <sy> <ex> <ey> [target_width speed [d]]
//   saída: "x,y,t" por linha, ou "dx,dy,t" se o último argumento for "d".
//      dump_path through <perfil> <seed> <target_width> <speed> <duration> x y x y [x y ...]
//      dump_path scroll <perfil> <seed> <amount> <speed> <duration>          saída: "amount,t"
//      dump_path box <seed> <left> <top> <width> <height>                    saída: "x,y"
#define MOUSENOISE_NO_WIN32
#include "mousenoise/mousenoise.hpp"

#include <cstdio>
#include <cstdlib>
#include <string>

using namespace mousenoise;

static Profile named(const std::string& name) {
    Profile p = name == "precise" ? profiles::precise()
              : name == "fast"    ? profiles::fast()
              : name == "lazy"    ? profiles::lazy()
              : name == "robotic" ? profiles::robotic()
                                  : profiles::natural();
    if (name == "spread") p.end_spread = 1.0;  // natural + chegada espalhada
    return p;
}

int main(int argc, char** argv) {
    const std::string first = argc > 1 ? argv[1] : "";
    auto num = [&](int i) { return std::atof(argv[i]); };
    auto big = [&](int i) { return static_cast<uint64_t>(std::strtoull(argv[i], nullptr, 10)); };
    if (first == "through" && argc >= 11 && argc % 2 == 1) {
        Profile p = named(argv[2]);
        p.target_width = num(4); p.speed = num(5); p.duration = num(6);
        std::vector<Vec2> points;
        for (int i = 7; i < argc; i += 2) points.push_back({num(i), num(i + 1)});
        for (auto& q : generate_path_through(points, p, big(3))) std::printf("%.17g,%.17g,%.17g\n", q.x, q.y, q.t);
        return 0;
    }
    if (first == "scroll" && argc == 7) {
        Profile p = named(argv[2]);
        p.speed = num(5); p.duration = num(6);
        for (auto& s : generate_scroll(std::atoi(argv[4]), p, big(3))) std::printf("%d,%.17g\n", s.amount, s.t);
        return 0;
    }
    if (first == "box" && argc == 7) {
        Vec2 q = point_in_box(num(3), num(4), num(5), num(6), big(2));
        std::printf("%.17g,%.17g\n", q.x, q.y);
        return 0;
    }
    if (argc != 7 && argc != 9 && argc != 10) {
        std::fprintf(stderr, "uso: dump_path perfil seed sx sy ex ey [target_width speed [d]]\n");
        return 2;
    }
    Profile p = named(first);
    if (argc >= 9) {
        double w = std::atof(argv[7]);
        if (w > 0) p.target_width = (std::max)(1.0, w);
        p.speed = std::atof(argv[8]);
    }
    uint64_t seed = std::strtoull(argv[2], nullptr, 10);
    Vec2 start{std::atof(argv[3]), std::atof(argv[4])};
    Vec2 end{std::atof(argv[5]), std::atof(argv[6])};
    std::string mode = (argc == 10) ? argv[9] : "";
    if (mode == "t" || mode == "td") {
        Tracker tr(start, p, seed);
        double dt = 1.0 / p.sample_rate;
        Vec2 g = end;
        for (int step = 1; step <= 140; ++step) {
            if (step >= 25 && step < 100) {
                g.x += 400.0 * dt;
                g.y += 250.0 * dt;
            }
            Vec2 drift = (step >= 50) ? Vec2{0.0, 120.0} : Vec2{0.0, 0.0};
            if (mode == "td") {
                Delta d = tr.step_delta(g, dt, drift);
                std::printf("%d,%d,%.17g\n", d.dx, d.dy, d.t);
            } else {
                Point pt = tr.step(g, dt, drift);
                std::printf("%.17g,%.17g,%.17g\n", pt.x, pt.y, pt.t);
            }
        }
        return 0;
    }
    auto path = generate_path(start, end, p, seed);
    if (mode == "d") {
        for (auto& d : to_deltas(path)) std::printf("%d,%d,%.17g\n", d.dx, d.dy, d.t);
    } else {
        for (auto& pt : path) std::printf("%.17g,%.17g,%.17g\n", pt.x, pt.y, pt.t);
    }
}
