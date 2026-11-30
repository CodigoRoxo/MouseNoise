// Demo: move e arrasta o mouse real de forma humanizada (Windows).
// Em outras plataformas, use generate_path + play com sua própria função de mover.
#include <mousenoise/mousenoise.hpp>

#include <cstdio>

int main() {
    using namespace mousenoise;
#ifdef _WIN32
    Mouse mouse(profiles::natural());
    std::puts("Movendo o mouse em 2s... (mexa o mouse pra ver a diferenca)");
    std::this_thread::sleep_for(std::chrono::seconds(2));
    mouse.move_to(300, 300);
    mouse.move_to(1100, 260);
    mouse.move_to(500, 600);
#else
    auto path = generate_path({100, 300}, {900, 250}, profiles::natural(), 42);
    for (auto& p : path) std::printf("%.3f  (%.1f, %.1f)\n", p.t, p.x, p.y);
#endif
}
