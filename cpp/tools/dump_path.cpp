// Imprime uma trajetória como CSV. Usado pelo teste de paridade.
// uso: dump_path <perfil> <seed> <sx> <sy> <ex> <ey> [target_width speed [d]]
//   saída: "x,y,t" por linha, ou "dx,dy,t" se o último argumento for "d".
#define MOUSENOISE_NO_WIN32
#include "mousenoise/mousenoise.hpp"

#include <cstdio>
#include <cstdlib>
#include <string>

int main(int argc, char** argv) {
    if (argc != 7 && argc != 9 && argc != 10) {
        std::fprintf(stderr, "uso: dump_path perfil seed sx sy ex ey [target_width speed [d]]\n");
        return 2;
    }
    std::string name = argv[1];
    using namespace mousenoise;
    Profile p = name == "precise" ? profiles::precise()
              : name == "fast"    ? profiles::fast()
              : name == "lazy"    ? profiles::lazy()
              : name == "robotic" ? profiles::robotic()
                                  : profiles::natural();
    if (name == "spread") p.end_spread = 1.0;  // natural + chegada espalhada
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
