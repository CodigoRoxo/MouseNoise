// Testa mousenoise::Mouse com um Backend próprio, sem Windows: roda em qualquer sistema.
#define MOUSENOISE_NO_WIN32
#include "mousenoise/mousenoise.hpp"

#include <cstdio>
#include <string>

static int g_failures = 0;
#define CHECK(cond) \
    do { if (!(cond)) { std::printf("FALHOU linha %d: %s\n", __LINE__, #cond); ++g_failures; } } while (0)

template <class E, class F> static bool throws(F f) {
    try { f(); } catch (const E&) { return true; }
    return false;
}

int main() {
    using namespace mousenoise;
    std::vector<std::string> log;
    int x = 0, y = 0;
    Backend b;
    b.move = [&](int nx, int ny) { x = nx; y = ny; log.push_back("move"); };
    b.press = [&](Button k) { log.push_back(k == Button::right ? "right down" : "down"); };
    b.release = [&](Button k) { log.push_back(k == Button::right ? "right up" : "up"); };
    b.scroll = [&](int dx, int dy) { log.push_back("scroll " + std::to_string(dx) + " " + std::to_string(dy)); };
    Profile quick = profiles::fast();
    quick.speed = 6;
    Mouse mouse(b, quick);

    mouse.click(300, 200, 0, 1.0, Button::right);
    CHECK(x == 300 && y == 200 && log.back() == "right up" && log[log.size() - 2] == "right down");
    CHECK(mouse.position().x == 300 && mouse.position().y == 200);  // sem `position`: último ponto enviado
    mouse.move_by(-50, 20);
    CHECK(x == 250 && y == 220);
    log.clear();
    mouse.scroll(-240);
    mouse.scroll(120, /*horizontal=*/true);
    CHECK((log == std::vector<std::string>{"scroll 0 -120", "scroll 0 -120", "scroll 120 0"}));
    log.clear();
    mouse.drag_to(10, 20);
    CHECK(log.front() == "down" && log.back() == "up" && x == 10 && y == 20);

    // Erro no meio do arraste não deixa o botão preso.
    Backend broken = b;
    broken.move = [](int, int) { throw std::runtime_error("caiu"); };
    log.clear();
    CHECK(throws<std::runtime_error>([&] { Mouse(broken, quick).drag_to(90, 90); }));
    CHECK((log == std::vector<std::string>{"down", "up"}));

    // stop() de outra thread.
    Profile slow = quick;
    slow.speed = 1;
    slow.duration = 3;
    log.clear();
    std::thread other([&] { std::this_thread::sleep_for(std::chrono::milliseconds(120)); mouse.stop(); });
    CHECK(throws<MovementStopped>([&] { mouse.click(900, 500, slow); }));
    other.join();
    CHECK(!log.empty() && log.back() == "move");

    // Modo relativo e funções que faltam.
    int sx = 0, sy = 0;
    Backend rel;
    rel.move_relative = [&](int dx, int dy) { sx += dx; sy += dy; };
    Mouse(rel, quick, /*relative=*/true).move_by(120, -40);
    CHECK(sx == 120 && sy == -40);
    CHECK(throws<std::invalid_argument>([&] { Mouse m(rel, quick); }));
    CHECK(throws<std::logic_error>([&] { Mouse(rel, quick, true).scroll(-120); }));

    std::puts(g_failures ? "test_backend: FALHOU" : "test_backend: ok");
    return g_failures;
}
