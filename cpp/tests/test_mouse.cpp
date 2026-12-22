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
        default: g_log.push_back("?");
    }
    return 1;
}
#define SetCursorPos fake_set
#define GetCursorPos fake_get
#define SendInput fake_send
#include "mousenoise/mousenoise.hpp"

static int g_failures = 0;
#define CHECK(cond) \
    do { if (!(cond)) { std::printf("FALHOU linha %d: %s\n", __LINE__, #cond); ++g_failures; } } while (0)

template <class F> static bool throws(F f) {
    try { f(); } catch (const std::invalid_argument&) { return true; }
    return false;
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
