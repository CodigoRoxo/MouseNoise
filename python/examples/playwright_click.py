"""Clica num botão de uma página com movimento humanizado, usando Playwright.

    pip install playwright && playwright install chromium
    python python/examples/playwright_click.py

Não usa o mouse do seu computador: os eventos vão direto para a página.
"""

from playwright.sync_api import sync_playwright

from mousenoise import CallbackBackend, Mouse

HTML = """
<button style="position:absolute; left:700px; top:480px; width:120px; height:40px"
        onclick="this.textContent = 'Clicado!'">Enviar</button>
"""


def mouse_for(page, **kwargs) -> Mouse:
    """Liga o MouseNoise ao mouse virtual de uma página do Playwright."""
    mouse = Mouse(CallbackBackend(
        move=page.mouse.move,
        press=lambda button: page.mouse.down(button=button, click_count=mouse.click_count),
        release=lambda button: page.mouse.up(button=button, click_count=mouse.click_count),
        scroll=lambda dx, dy: page.mouse.wheel(dx, -dy),  # no navegador, positivo desce
    ), **kwargs)
    return mouse


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1000, "height": 700})
        page.set_content(HTML)

        mouse = mouse_for(page, profile="natural")
        box = page.locator("button").bounding_box()
        mouse.click_box(box["x"], box["y"], box["width"], box["height"])

        print(page.locator("button").text_content())  # Clicado!
        browser.close()
