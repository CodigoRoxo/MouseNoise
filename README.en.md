<p align="center"><img src="assets/logo.png" alt="MouseNoise" width="600"></p>

# MouseNoise

[Português](README.md) · **English**

[![tests](https://github.com/CodigoRoxo/MouseNoise/actions/workflows/tests.yml/badge.svg)](https://github.com/CodigoRoxo/MouseNoise/actions/workflows/tests.yml)

**Humanized mouse movement, with the same logic in Python and C++.**

You say **where** the mouse should end up and MouseNoise takes care of **how**: instead of teleporting or moving in a straight line, it generates paths like the ones a real hand makes.

![Sample paths: the natural and fast profiles next to a robotic straight line](docs/preview.svg)

- **Natural arc** (cubic Bézier)
- **Bell-shaped velocity** (minimum-jerk): speeds up fast, slows down gently
- **Fitts's law timing**: longer distances and smaller targets take longer
- **Organic noise** (Perlin), **hand tremor** and **timing jitter**
- **Misses like a person**: sometimes stops short of the target or goes past it, then corrects
- **Natural clicks**: the pause before a click and the time the button is held both vary
- **Final hook**: the slight up or down turn on arrival
- **A complete mouse**: double-click, drag, scroll, paths through several points, and stopping midway
- **Absolute or relative mode**: `SetCursorPos` or deltas (remote desktops, VMs)
- **Deterministic by seed**: same seed, same path, **in either language**
- **Zero dependencies**

| Language | Where |
|---|---|
| Python 3.8+ | [`python/`](python/) |
| C++17, header-only | [`cpp/include/mousenoise/mousenoise.hpp`](cpp/include/mousenoise/mousenoise.hpp) |

<details>
<summary><b>📸 See each feature in action</b> (captions in Portuguese)</summary>

![25 different paths between the same two points](docs/variety.svg)
![The hook at the end of a movement](docs/hook.svg)
![Overshoot and correction](docs/overshoot.svg)
![Velocity profile](docs/velocity.svg)

</details>

**Jump to:** [Installation](#installation) · [Quick start](#quick-start) · [I want to…](#i-want-to) · [Styles](#choosing-the-movement-style) · [Speed](#fast-without-looking-robotic) · [Several points](#going-through-several-points-and-drawing) · [Scrolling](#scrolling) · [Stopping](#stopping-midway) · [Maximum realism](#recipe-as-realistic-as-possible) · [Settings](#most-useful-settings) · [Browser](#browser-playwright) · [Limitations](#known-limitations)

## Installation

### Python (3.8 or newer)

```bash
pip install "git+https://github.com/CodigoRoxo/MouseNoise.git#subdirectory=python"
```

No Git installed? Use the zip:

```bash
pip install "https://github.com/CodigoRoxo/MouseNoise/archive/refs/heads/main.zip#subdirectory=python"
```

| System | What else you need |
|---|---|
| Windows | Nothing. |
| macOS | `pip install pynput`, then allow your terminal in *Settings → Privacy & Security → Accessibility*. |
| Linux (X11) | `pip install pynput`. Wayland usually blocks programs that move the cursor. |
| Browser | Nothing besides [Playwright](#browser-playwright) or [Selenium](#browser-selenium). |
| Engine or any other API | Nothing: [plug in your own functions](#any-other-api). |

### C++17

The simplest way is to **copy [`mousenoise.hpp`](cpp/include/mousenoise/mousenoise.hpp) into your project** and use `#include "mousenoise.hpp"`. With CMake, the include has a folder (`#include "mousenoise/mousenoise.hpp"`):

```cmake
add_subdirectory(MouseNoise/cpp)
target_link_libraries(your_app PRIVATE mousenoise::mousenoise)
```

## Quick start

```python
from mousenoise import Mouse

mouse = Mouse(profile="natural")
mouse.move_to(800, 400)
mouse.click(300, 300)
mouse.click(300, 300, button="right")
mouse.drag_to(1200, 420)          # drags from the current position to the point
mouse.scroll(-600)                # scrolls down
```
```cpp
#include "mousenoise.hpp"

int main() {
    mousenoise::Mouse mouse(mousenoise::profiles::natural());   // works out of the box on Windows
    mouse.move_to(800, 400);
    mouse.click(300, 300);
    mouse.drag_to(1200, 420);
    mouse.scroll(-600);
}
```

Want to see it work **without moving your mouse**? Ask for the points only:

```python
from mousenoise import generate_path

for p in generate_path((100, 300), (900, 250), seed=42):
    print(f"{p.t:.3f}s  x={p.x:.1f}  y={p.y:.1f}")
```

Or draw the movement to an image file, straight from the terminal, to choose a style:

```bash
python -m mousenoise --profile precise --speed 1.5 --set tremor_px=0 --open
python -m mousenoise 100,300 500,100 900,300 --width 40 -o path.svg
```

### `Mouse` methods (Python)

| Method | What it does |
|---|---|
| `move_to(x, y)` | Moves to a point on the screen. |
| `move_by(dx, dy)` | Moves from wherever the cursor is. |
| `move_through([(x1, y1), (x2, y2)])` | [Goes through several points](#going-through-several-points-and-drawing) without stopping. |
| `click(x, y, button="left", clicks=1)` | Moves and clicks. Without `x` and `y`, clicks in place. |
| `double_click(x, y)` | Double-click. For a triple one, `click(x, y, clicks=3)`. |
| `click_box(left, top, width, height)` | Clicks inside an element, at a point that varies every time. Also takes the whole box. |
| `drag_to(x, y, button="left")` | Presses, moves and releases. The button is released even on an error or Ctrl+C. |
| `scroll(amount)` | [Scrolls](#scrolling): positive goes up, negative goes down. |
| `hold(button="left")` | Keeps the button down inside a `with` block. There are also `press()` and `release()`. |
| `stop()` | [Interrupts](#stopping-midway) the action in progress. |
| `path_to(x, y)` | Returns the points only, without moving. |

The ones that move accept these two options, plus `profile` and loose fields ([styles](#choosing-the-movement-style)). `scroll` also accepts `speed`, `profile` and loose fields. The C++ `Mouse` class has the same methods, except `path_to`.

| Option | Effect |
|---|---|
| `target_width` | Target size in px (default 20). Smaller targets take longer (Fitts's law). |
| `speed` | Multiplier: `2.0` takes half the time, `0.5` twice as long (always between the profile's `min_duration` and `max_duration`, 0.08 s and 2.5 s by default). |

In the constructor, `seed=42` always repeats the same movements, which is handy in tests.

## I want to…

| I want to… | Use |
|---|---|
| Just move, with no setup | `mouse.move_to(x, y)` |
| Move fast, almost straight | `mouse.move_to(x, y, speed=2)` |
| Go as fast as possible, still natural | `mouse.move_to(x, y, profile="fast", speed=2.5)` |
| Move slowly, with more noise | `mouse.move_to(x, y, speed=0.5)` |
| Arrive in an exact time | `mouse.move_to(x, y, duration=0.4)` |
| Click an element whose box I know | `mouse.click_box(left, top, width, height)` |
| Double-click | `mouse.double_click(x, y)` |
| Scroll the page down | `mouse.scroll(-600)` |
| Open a menu inside another | `mouse.move_through([(x1, y1), (x2, y2)])` |
| Draw with the button held down | `with mouse.hold():` |
| Cancel a movement midway | `mouse.stop()` |
| Hit a small target carefully | `mouse.click(x, y, profile="precise", target_width=12)` |
| Avoid clicking the exact same pixel | `mouse.click(x, y, target_width=40, end_spread=0.7)` |
| Use a style for one part of the code | `with mouse.using("precise"):` |
| Change the style while the program runs | `mouse.profile = "fast"` |
| Never go past the target | `mouse.move_to(x, y, overshoot_chance=0)` |
| A straight line, no humanization | `mouse.move_to(x, y, profile="robotic")` |
| Use it with `await` | `mouse = AsyncMouse()` |
| Automate a web page | `playwright_mouse(page)` or `selenium_mouse(driver)` |
| See the movement before using it | `python -m mousenoise --open` |
| Get the points only, without moving | `mouse.path_to(x, y)` or `generate_path(a, b)` |

## Choosing the movement style

You pass `(x, y)` and the smoothing is already there. The **style** can be set in four places:

**1. Base**, for the whole project. Create the mouse once and import it from your other files:

```python
from mousenoise import PROFILES, Mouse

PROFILES["mine"] = PROFILES["natural"].with_(arc_strength=0.18)   # optional: your own named style
mouse = Mouse(profile="mine", speed=1.2)
```

**2. On the line**, for that movement only:

```python
mouse.move_to(800, 400, profile="precise")
mouse.click(300, 300, speed=0.8, tremor_px=0)      # any profile field works here
```

**3. In a block**, for everything inside it:

```python
if filling_a_form:
    with mouse.using("precise", speed=0.9):
        mouse.click(400, 250)
        mouse.click(400, 300)
else:
    with mouse.using("fast"):
        mouse.move_to(1200, 600)
```

**4. While the program runs**, for example when a key is pressed (here with `pip install pynput`):

```python
from pynput import keyboard

def on_press(key):
    if key == keyboard.Key.f8:
        mouse.profile = "precise"                  # applies from the next movement on

keyboard.Listener(on_press=on_press).start()
```

The line beats the block, which beats the base. `speed` multiplies: a base of `1.2` with `speed=0.5` on the line gives `0.6`. Complete example: [`styles.py`](python/examples/styles.py).

In C++:

```cpp
mousenoise::Mouse mouse(mousenoise::profiles::natural());        // base
mouse.move_to(800, 400, mousenoise::profiles::precise());        // this line only
{
    auto block = mouse.using_profile(mousenoise::profiles::fast());
    mouse.click(300, 300);                                       // this block only
}
mouse.set_profile(mousenoise::profiles::lazy());                 // changes the base
```

### Which style should I use?

| Style | How it moves | 800 px to a 20 px target |
|---|---|---|
| `natural` (default) | A person at an everyday pace | ~1.1 s |
| `precise` | Careful, almost straight, for small targets | ~1.4 s |
| `fast` | A quick user: straighter path, goes past the target more often | ~0.8 s |
| `lazy` | Unhurried, with more tremor | ~1.7 s |
| `robotic` | Straight line, no variation | ~1.1 s |

![The five profiles side by side](docs/profiles.svg)

### Fast without looking robotic

Use `speed`. It does more than shorten the time: it also changes the shape of the path. The faster it goes, the straighter and cleaner it gets, with only a slight irregularity. The slower it goes, the more waviness and tremor.

![Paths at speed 0.4, 1, 2 and 4](docs/speed.svg)

```python
mouse.move_to(800, 400, speed=2)                       # quick and almost straight
mouse.move_to(800, 400, profile="fast", speed=2.5)     # very quick, still speeds up and slows down
mouse.move_to(800, 400, speed=0.5)                     # slow, with more noise
```
```cpp
mousenoise::Mouse mouse;
mouse.move_to(800, 400, /*target_width=*/0, /*speed=*/2.0);   // 0 = uses the profile's target_width
```

| `speed` (`natural`, 800 px) | Time | Average deviation from the straight line |
|---|---|---|
| `0.5` | 2.2 s | 47 px |
| `1` | 1.1 s | 43 px |
| `2` | 0.55 s | 27 px |
| `3` | 0.37 s | 20 px |
| `5` | 0.22 s | 14 px |

Studies show that [faster movements are smoother](https://www.frontiersin.org/journals/human-neuroscience/articles/10.3389/fnhum.2016.00609/full); how much the path straightens is our own choice. To control it, use `speed_straightness`: with `0`, `speed` only changes the time; `0.7` is the default; `1.5` is almost straight at `speed=2` already.

**Need an exact time?** Use `duration`, in seconds. The path adapts: a short time comes out straighter, a long one wavier.

```python
mouse.move_to(800, 400, duration=0.4)                  # arrives in 0.4 s
```
```cpp
mousenoise::Profile p = mousenoise::profiles::natural();
p.duration = 0.4;
mouse.move_to(800, 400, p);
```

Pick one or the other: `speed` and `duration` on the same line raise an error.

### Going through several points and drawing

`move_through` passes over every point without stopping at any of them, and only slows down at the turns. It suits cascading menus, where the cursor can't leave the path:

![A cascading menu and a star drawn with the mouse (captions in Portuguese)](docs/through.svg)

```python
mouse.move_through([(300, 200), (300, 420), (560, 420)], target_width=24)

with mouse.hold():                                     # draws with the button held down
    mouse.move_through([(600, 300), (700, 420), (560, 380)])
```
```cpp
mouse.move_through({{300, 200}, {300, 420}, {560, 420}}, 24);
{
    auto button = mouse.hold();                        // released at the end of the block
    mouse.move_through({{600, 300}, {700, 420}, {560, 380}});
}
```

The cursor stays inside a band as wide as `target_width`, measured around the line between the points. In a menu, pass the height of an item. A smaller value gives a more faithful stroke; a larger one, wider turns. Only the natural error on arrival can go a few pixels past the last point (`overshoot_chance=0` turns it off).

### Scrolling

`120` is one notch of the wheel. Positive goes up, negative goes down. Notches come in short bursts, with a pause for the finger to move back:

![Wheel notches over time in each style (captions in Portuguese)](docs/scroll.svg)

```python
mouse.scroll(-600)                                     # 5 notches down
mouse.scroll(-2400, profile="precise")                 # like someone reading
mouse.scroll(-600, duration=0.5)                       # in half a second
mouse.scroll(240, horizontal=True)                     # to the right
```
```cpp
mouse.scroll(-600);
mouse.scroll(-2400, mousenoise::profiles::precise());
mouse.scroll(240, /*horizontal=*/true);
```

To tune the rhythm: `scroll_tick` (time between notches), `scroll_burst` (notches per burst) and `scroll_pause` (pause between bursts).

### Stopping midway

`stop()` interrupts the action in progress. Call it from another thread or a hotkey (here with `pip install pynput`):

```python
from mousenoise import MovementStopped
from pynput import keyboard

def on_press(key):
    if key == keyboard.Key.esc:
        mouse.stop()

keyboard.Listener(on_press=on_press).start()
try:
    mouse.click(900, 500)
except MovementStopped:
    print("Stopped before clicking.")
```

The code that was moving gets `MovementStopped`: the click that would come next doesn't happen, and a held button is released. If nothing is in progress, `stop()` does nothing and returns `False`; to end a whole loop, set a variable of your own too. C++ works the same way, with `mousenoise::MovementStopped`.

### Recipe: as realistic as possible

`natural` is already calibrated. To go further, pass the real target size, let the landing point vary, and leave some time between actions, like someone reading the screen:

```python
import random
import time

from mousenoise import Mouse

mouse = Mouse(profile="natural")                   # no seed: every run is different

def click_on(x, y, w, h):
    """x, y, w, h: position and size of the element on the screen."""
    mouse.click_box(x, y, w, h)                    # the size sets the point and the care taken
    time.sleep(random.uniform(0.4, 1.5))           # pause before the next action

click_on(700, 480, 120, 40)
```

- **Target size matters most:** it is what makes a large button quick to reach and a small icon take care. `click_box` handles it for you; with `click`, pass `target_width`.
- **With `click` and `end_spread`, always pass the real size.** The default is 20 px, and on a smaller target the click may land outside.
- **Raise `speed` only if you need to:** at `1.2`, `natural` is already quicker than most people. The path adapts to the speed by itself.
- **Don't overdo tremor and curve.** High values look more artificial, not less.

### Most useful settings

| Field | What it changes | `natural` |
|---|---|---|
| `speed` | Overall speed; also [straightens the path](#fast-without-looking-robotic) | `1.0` |
| `speed_straightness` | How much speed straightens the path | `0.7` |
| `duration` | Fixed total time, in s (`0` = worked out from the distance and the target) | `0` |
| `arc_strength` | How much the path curves (`0` = straight) | `0.12` |
| `wobble` | Waviness of the path | `0.025` |
| `tremor_px` | Hand tremor, in px | `0.6` |
| `overshoot_chance` | Chance of going past the target and coming back | `0.15` |
| `undershoot_chance` | Chance of stopping short, then finishing | `0.40` |
| `end_spread` | Varies the landing point inside the target: `0` = always exact, `1` = uses the whole `target_width` | `0` |
| `click_pause_min` / `click_pause_max` | Pause between arriving and clicking, in s | `0.04` / `0.14` |
| `click_hold_min` / `click_hold_max` | How long the button is held, in s | `0.06` / `0.13` |
| `click_gap_min` / `click_gap_max` | Pause between the clicks of a double-click, in s | `0.05` / `0.12` |
| `scroll_tick` / `scroll_burst` / `scroll_pause` | Time between notches, notches per burst and pause between bursts | `0.045` / `5` / `0.22` |

Every field is listed in [SPEC.md §2](SPEC.md#2-perfil) (in Portuguese; field names are in English).

> **Where do the numbers come from?** The pace was tuned to stay close to what mouse studies measure: in ISO 9241-9 tests, people [rarely exceed 5 bits/s](https://yorku.ca/mack/hfes2009.html). `natural` runs at about 4.8. Click and scroll timings are an estimate: we found no study with those values. The result has not been compared with recordings of real people yet.

## Use cases

### Desktop automation

If you know the box of the element, `click_box` picks a point inside it and fits the timing to its size:

```python
x, y, w, h = find_button()        # your own detection
mouse.click_box(x, y, w, h)
```

### Browser (Playwright)

Events go straight to the page, headless mode included, and your computer's mouse stays free:

```python
from mousenoise import playwright_mouse

mouse = playwright_mouse(page, profile="natural")
mouse.click_box(page.locator("button").bounding_box())
mouse.scroll(-600)                                         # in the browser, the unit is px
```

Playwright's async API works the same way, with `await`:

```python
from mousenoise import async_playwright_mouse

mouse = async_playwright_mouse(page)
await mouse.click_box(await page.locator("button").bounding_box())
```

Complete, ready-to-run example: [`playwright_click.py`](python/examples/playwright_click.py).

### Browser (Selenium)

```python
from mousenoise import element_box, selenium_mouse

mouse = selenium_mouse(driver)
mouse.click_box(element_box(driver.find_element("css selector", "button")))
```

Use `element_box`, not `element.rect`: the latter counts from the top of the page and is off after scrolling.

### Any other API

`CallbackBackend` connects MouseNoise to your own functions. Only `move` is required:

```python
from mousenoise import CallbackBackend, Mouse

mouse = Mouse(CallbackBackend(
    move=lambda x, y: print("move", x, y),
    press=lambda button: print("press", button),
    release=lambda button: print("release", button),
    scroll=lambda dx, dy: print("scroll", dx, dy),         # dy > 0 goes up
))
mouse.click(300, 200)
```

In C++, outside Windows or inside an engine, the idea is the same:

```cpp
mousenoise::Backend b;
b.move    = [](int x, int y) { /* your API */ };
b.press   = [](mousenoise::Button button) { /* your API */ };
b.release = [](mousenoise::Button button) { /* your API */ };
mousenoise::Mouse mouse(b, mousenoise::profiles::natural());
mouse.click(300, 200);
```

### Remote desktops and VMs (relative mode)

Some of them ignore absolute positioning. With `relative=True`, the path becomes integer deltas that add up exactly to the destination:

```python
mouse = Mouse(profile="natural", relative=True)
mouse.move_by(250, -40)
```
```cpp
mousenoise::Mouse mouse(mousenoise::profiles::natural(), /*relative=*/true);
mouse.move_by(250, -40);
```

### Just the points: animations, demos, research

```python
from mousenoise import generate_path, to_deltas

path = generate_path((100, 300), (900, 250), profile="fast", seed=42, target_width=24, speed=1.2)
for p in path:
    print(p.t, p.x, p.y)
for dx, dy, t in to_deltas(path):
    print(t, dx, dy)
```
```cpp
auto path = mousenoise::generate_path({100, 300}, {900, 250}, mousenoise::profiles::fast(), 42, 24, 1.2);
mousenoise::play(path, [](int x, int y) { /* your API */ });
mousenoise::play_relative(path, [](int dx, int dy) { /* your API */ });
```

`generate_path` and `play` work on any platform in C++ too.

### Without blocking your program

Movements of the `Mouse` class are blocking. With `asyncio`, use `AsyncMouse`, which has the same methods:

```python
from mousenoise import AsyncMouse

mouse = AsyncMouse(profile="natural")
await mouse.click(300, 300)
async with mouse.hold():
    await mouse.move_through([(300, 200), (420, 260)])
```

Cancelling the task interrupts the movement and releases the button. In a GUI, run it in another thread:

```python
threading.Thread(target=mouse.move_to, args=(800, 400)).start()       # Tkinter, Qt...
```

## Backends (Python)

`Win32Backend` (default on Windows), `PynputBackend`, `PyAutoGUIBackend` and `CallbackBackend` (your own `move`, `position`, `press`, `release`, `move_relative` and `scroll`). To choose one: `Mouse(PynputBackend())`.

## Known limitations

- **Blocking:** `move_to`, `click`, `drag_to` and `play` hold the current thread until they finish.
- **Scrolling outside Windows:** the system only takes whole notches of the wheel. An amount that isn't a multiple of 120 is kept and added to the next scroll.
- **The C++ `Mouse` class works out of the box on Windows only.** Elsewhere, [pass your own functions](#any-other-api).
- **Selenium is slower:** every point is a request to the browser, so very fast movements may take a little longer than planned.
- **Overshoot goes a few pixels past the target.** For targets right at the screen edge this can get in the way, especially in relative mode. Turn it off with `PROFILES["natural"].with_(overshoot_chance=0)`.
- **Relative mode on the desktop:** with "Enhance pointer precision" on, Windows accelerates the deltas and the cursor won't stop at the exact point. On the desktop, use absolute mode (the default).
- **Several monitors with different scaling:** Windows may convert coordinates between them. Check the point before clicking.

## How it works

The algorithm is described in **[SPEC.md](SPEC.md)** (in Portuguese). Python and C++ use the same RNG (SplitMix64) in the same order, and a parity test compares them point by point. Want to port it to JS, C# or Rust? Follow the SPEC and add your port to `tests/test_parity.py`. PRs are welcome!

Running the tests on Windows (with Visual Studio):

```powershell
./cpp/build.ps1
python -m pip install pytest
python -m pytest tests
```

On Linux and macOS, build the C++ part with CMake before running `pytest`:

```bash
cmake -S cpp -B cpp/build -DCMAKE_BUILD_TYPE=Release && cmake --build cpp/build
```

No test touches your mouse.

## Responsible use

For personal automation, interface testing, demos, accessibility and research. Respect terms of use: many online games and platforms forbid input automation.

## License

[MIT](LICENSE)
