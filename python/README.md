# mousenoise

Humanized mouse movement for Python: natural arc, organic noise, tremor, overshoot and human timing. Zero dependencies.

*Movimento de mouse humanizado para Python: arco natural, ruído orgânico, tremor, overshoot e tempo humano. Zero dependências.*

```bash
pip install mousenoise
```

```python
from mousenoise import Mouse

mouse = Mouse(profile="natural")
mouse.move_to(800, 400)
mouse.click_box(700, 480, 120, 40)      # left, top, width, height
mouse.scroll(-600)
```

Also: `AsyncMouse`, `playwright_mouse(page)`, `selenium_mouse(driver)`, and `python -m mousenoise --open` to preview a movement.

Full documentation / Documentação completa:
[English](https://github.com/CodigoRoxo/MouseNoise/blob/main/README.en.md) ·
[Português](https://github.com/CodigoRoxo/MouseNoise/blob/main/README.md)
