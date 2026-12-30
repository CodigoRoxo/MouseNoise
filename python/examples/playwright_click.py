"""Clica num botão de uma página com movimento humanizado, usando Playwright.

    pip install playwright && playwright install chromium
    python python/examples/playwright_click.py

Não usa o mouse do seu computador: os eventos vão direto para a página.
"""

from playwright.sync_api import sync_playwright

from mousenoise import playwright_mouse

HTML = """
<button style="position:absolute; left:700px; top:480px; width:120px; height:40px"
        onclick="this.textContent = 'Clicado!'">Enviar</button>
"""


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1000, "height": 700})
        page.set_content(HTML)

        mouse = playwright_mouse(page, profile="natural")
        mouse.click_box(page.locator("button").bounding_box())

        print(page.locator("button").text_content())  # Clicado!
        browser.close()
