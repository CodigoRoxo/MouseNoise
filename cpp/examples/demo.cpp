// Demo interativo para testar no Paint (Windows):
// Só move o mouse (via SendInput relativo, sem mexer em cliques).
// Abra o Paint, escolha o pincel e segure o botão esquerdo no canvas!
#include "mousenoise/mousenoise.hpp"

#include <cmath>
#include <cstdio>

int main() {
    using namespace mousenoise;
#ifdef _WIN32
    std::puts("=== Demo MouseNoise (modo relativo / SendInput) ===");
    std::puts("Voce tem 3 segundos para clicar na janela do Paint...");
    std::this_thread::sleep_for(std::chrono::seconds(3));
    std::puts("Pronto! Segure o BOTAO ESQUERDO no canvas do Paint para desenhar (ESC para sair).");

    // Destinos relativos (dx, dy) a partir de onde você clicou no canvas
    const Vec2 waypoints[] = {
        {320.0, 0.0},
        {320.0, 140.0},
        {0.0,   140.0},
        {0.0,   0.0},
    };

    while (!(GetAsyncKeyState(VK_ESCAPE) & 0x8000)) {
        if (GetAsyncKeyState(VK_LBUTTON) & 0x8000) {
            Tracker tr({0.0, 0.0}, profiles::natural());
            size_t idx = 0;
            int hold_settled = 0;

            // Enquanto o botão esquerdo continuar pressionado, move suavemente sem mexer no clique
            while ((GetAsyncKeyState(VK_LBUTTON) & 0x8000) && !(GetAsyncKeyState(VK_ESCAPE) & 0x8000)) {
                Vec2 target = waypoints[idx];
                Delta d = tr.step_delta(target, 0.008);
                if (d.dx != 0 || d.dy != 0) {
                    INPUT in{};
                    in.type = INPUT_MOUSE;
                    in.mi.dx = d.dx;
                    in.mi.dy = d.dy;
                    in.mi.dwFlags = MOUSEEVENTF_MOVE;  // APENAS move o mouse, não altera o clique!
                    SendInput(1, &in, sizeof(INPUT));
                }
                if (tr.settled(2.0, 25.0)) {
                    if (++hold_settled > 15) {  // pequena pausa no vértice antes de mudar o alvo
                        idx = (idx + 1) % 4;
                        hold_settled = 0;
                    }
                }
                std::this_thread::sleep_for(std::chrono::milliseconds(8));
            }
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(15));
    }
#else
    auto path = generate_path({100, 300}, {900, 250}, profiles::natural(), 42);
    for (auto& p : path) std::printf("%.3f  (%.1f, %.1f)\n", p.t, p.x, p.y);
#endif
}
