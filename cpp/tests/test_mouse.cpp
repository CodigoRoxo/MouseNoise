// Testa mousenoise::Mouse SEM mexer no cursor: as funções do Windows viram funções falsas.
// windows.h entra antes e sem NOMINMAX de propósito, o pior caso de quem importa o header.
#include <windows.h>

#include <cstdio>
#include <string>
#include <vector>

static POINT g_pos{0, 0};
static std::vector<std::string> g_log;
static long g_max_y = 0;
static BOOL fake_set(int x, int y) { g_pos = {x, y}; g_max_y = max(g_max_y, labs(y)); g_log.push_back("move"); return TRUE; }
static BOOL fake_get(POINT* p) { *p = g_pos; return TRUE; }
static UINT fake_send(UINT, INPUT* in, int) {
    switch (in->mi.dwFlags) {
        case MOUSEEVENTF_MOVE: g_pos.x += in->mi.dx; g_pos.y += in->mi.dy; g_log.push_back("rel"); break;
        case MOUSEEVENTF_LEFTDOWN: g_log.push_back("left down"); break;
        case MOUSEEVENTF_LEFTUP: g_log.push_back("left up"); break;
        case MOUSEEVENTF_RIGHTDOWN: g_log.push_back("right down"); break;
        case MOUSEEVENTF_RIGHTUP: g_log.push_back("right up"); break;
        case MOUSEEVENTF_WHEEL: g_log.push_back("wheel " + std::to_string(int(in->mi.mouseData))); break;
        case MOUSEEVENTF_HWHEEL: g_log.push_back("hwheel " + std::to_string(int(in->mi.mouseData))); break;
        default: g_log.push_back("?");
    }
    return 1;
}
#define SetCursorPos fake_set
#define GetCursorPos fake_get
#define SendInput fake_send
#include "mousenoise/mousenoise.hpp"

#include <thread>

static int g_failures = 0;
#define CHECK(cond) \
    do { if (!(cond)) { std::printf("FALHOU linha %d: %s\n", __LINE__, #cond); ++g_failures; } } while (0)

template <class E = std::invalid_argument, class F> static bool throws(F f) {
    try { f(); } catch (const E&) { return true; }
    return false;
}
static double seconds(std::chrono::steady_clock::time_point since) {
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - since).count();
}

int main() {
    using namespace mousenoise;
    Mouse mouse(profiles::fast());

    mouse.move_to(300, 200);
    CHECK(g_pos.x == 300 && g_pos.y == 200 && g_log.size() > 5);

    g_log.clear();
    mouse.click(320, 210, 0, 1.0, Button::right);
    CHECK(g_pos.x == 320 && g_pos.y == 210);
    CHECK(g_log[g_log.size() - 2] == "right down" && g_log.back() == "right up");

    g_log.clear();
    mouse.click();
    CHECK((g_log == std::vector<std::string>{"left down", "left up"}));

    g_log.clear();
    mouse.drag_to(100, 100);
    CHECK(g_pos.x == 100 && g_pos.y == 100);
    CHECK(g_log.front() == "left down" && g_log.back() == "left up");

    // Parâmetro inválido não pode deixar o botão pressionado.
    g_log.clear();
    CHECK(throws([&] { mouse.drag_to(5, 5, 0, -1.0); }));
    CHECK(g_log.empty());

    // Estilo por linha, por bloco e troca da base.
    Profile straight = profiles::robotic();
    straight.speed = 3;
    auto is_straight = [&](auto action) {
        g_pos = {0, 0};
        g_max_y = 0;
        action();
        return g_max_y == 0;
    };
    Profile curved = profiles::fast();
    curved.arc_strength = 0.6;
    curved.speed = 3;
    mouse.set_profile(curved);
    CHECK(!is_straight([&] { mouse.move_to(400, 0); }));
    CHECK(is_straight([&] { mouse.move_to(400, 0, straight); }));
    {
        auto block = mouse.using_profile(straight);
        CHECK(is_straight([&] { mouse.move_to(400, 0); }));
        CHECK(!is_straight([&] { mouse.move_to(400, 0, curved); }));
        CHECK(is_straight([&] { mouse.move_to(400, 0); }));
    }
    CHECK(!is_straight([&] { mouse.move_to(400, 0); }));
    Profile bad;
    bad.speed = 0;
    CHECK(throws([&] { mouse.set_profile(bad); }));
    CHECK(throws([&] { mouse.move_to(1, 1, bad); }));
    CHECK(!is_straight([&] { mouse.move_to(400, 0); }));

    // Clique duplo e triplo, apertar/soltar e botão segurado por escopo.
    Profile quick = profiles::fast();
    quick.speed = 6;
    mouse.set_profile(quick);
    const std::vector<std::string> twice{"left down", "left up", "left down", "left up"};
    g_log.clear();
    mouse.double_click();
    CHECK(g_log == twice);
    g_log.clear();
    mouse.double_click(60, 70);
    CHECK(g_pos.x == 60 && g_pos.y == 70 && g_log[g_log.size() - 5] == "move");
    CHECK((std::vector<std::string>(g_log.end() - 4, g_log.end()) == twice));
    g_log.clear();
    mouse.click(Button::right, 3);
    CHECK(g_log.size() == 6 && g_log.back() == "right up");
    CHECK(throws([&] { mouse.click(Button::left, 0); }));
    g_log.clear();
    try { auto held = mouse.hold(); throw 1; } catch (int) {}
    mouse.press(Button::right);
    mouse.release(Button::right);
    CHECK((g_log == std::vector<std::string>{"left down", "left up", "right down", "right up"}));

    // Passar por vários pontos: toca em cada um e termina no último.
    g_pos = {100, 100};
    g_log.clear();
    {
        auto held = mouse.hold();
        mouse.move_through({{300, 100}, {300, 260}, {520, 260}});
    }
    CHECK(g_pos.x == 520 && g_pos.y == 260 && g_log.front() == "left down" && g_log.back() == "left up");
    CHECK(throws([&] { mouse.move_through({}); }));

    // Caixa: sempre dentro dela.
    for (int i = 0; i < 30; ++i) {
        g_log.clear();
        mouse.click_box(300, 200, 60, 24);
        CHECK(g_pos.x >= 300 && g_pos.x < 360 && g_pos.y >= 200 && g_pos.y < 224 && g_log.back() == "left up");
    }
    CHECK(throws([&] { mouse.click_box(0, 0, 0, 5); }));

    // Rolagem.
    g_log.clear();
    mouse.scroll(-300);
    mouse.scroll(120, /*horizontal=*/true);
    mouse.scroll(120, profiles::fast());
    CHECK((g_log == std::vector<std::string>{"wheel -120", "wheel -120", "wheel -60", "hwheel 120", "wheel 120"}));

    // Duração fixa, no estilo; `speed` na linha acelera.
    Profile timed = profiles::natural();
    timed.duration = 0.3;
    g_pos = {0, 0};
    auto t0 = std::chrono::steady_clock::now();
    mouse.move_to(900, 300, timed);
    double took = seconds(t0);
    CHECK(took >= 0.299 && took < 0.5);
    {
        auto block = mouse.using_profile(timed);
        t0 = std::chrono::steady_clock::now();
        mouse.move_to(0, 0, 0, 2.0);
        took = seconds(t0);
        CHECK(took >= 0.149 && took < 0.29);
    }
    timed.duration = -1;
    CHECK(throws([&] { mouse.move_to(5, 5, timed); }));

    // stop(): interrompe, não clica e não deixa botão preso; depois tudo volta a funcionar.
    timed.duration = 3;
    timed.click_hold_min = timed.click_hold_max = 0.02;
    auto stopped = [&](auto action) {
        g_pos = {0, 0};
        g_log.clear();
        std::thread other([&] { std::this_thread::sleep_for(std::chrono::milliseconds(120)); CHECK(mouse.stop()); });
        auto begin = std::chrono::steady_clock::now();
        bool ok = throws<MovementStopped>(action);
        other.join();
        return ok && seconds(begin) < 1.0;
    };
    auto count = [&](const char* event) { return std::count(g_log.begin(), g_log.end(), event); };
    CHECK(!mouse.stop());
    CHECK(stopped([&] { mouse.move_to(900, 500, timed); }));
    CHECK(stopped([&] { mouse.click(900, 500, timed); }));
    CHECK(count("left down") == 0);
    CHECK(stopped([&] { mouse.drag_to(900, 500, timed); }));
    CHECK(count("left down") == 1 && count("left up") == 1);
    CHECK(stopped([&] { mouse.scroll(-6000, timed); }));
    CHECK(!mouse.stop());
    mouse.move_to(40, 40);
    CHECK(g_pos.x == 40 && g_pos.y == 40);
    Mouse copy = mouse;  // continua copiável
    copy.move_to(30, 30);
    CHECK(g_pos.x == 30);

    g_pos = {100, 100};
    Mouse rel(profiles::fast(), /*relative=*/true);
    rel.move_by(-80, 40);
    CHECK(g_pos.x == 20 && g_pos.y == 140);

    CHECK(throws([] { generate_path({0, 0}, {std::nan(""), 5}, profiles::natural(), 1); }));
    Profile p;
    p.max_duration = 0.5;
    p.overshoot_chance = 1.0;
    for (uint64_t s = 0; s < 50; ++s) {
        CHECK(generate_path({0, 0}, {1500, 700}, p, s).back().t <= 0.5 + 1e-9);
    }

    std::puts(g_failures ? "test_mouse: FALHOU" : "test_mouse: ok");
    return g_failures;
}
