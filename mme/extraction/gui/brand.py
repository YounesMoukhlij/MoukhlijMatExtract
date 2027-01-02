# mme/extraction/gui/brand.py
"""The program's mark, as in its logo (brand/mme-logo.svg and, on a dark background, brand/mme-logo-on-dark.svg): drawn on a
canvas, sharp at any size.

It imports nothing: the “Working …” window runs alone (python -I) and reads this file by its path."""

SIDE = 64  # the drawing's own units: a square of 64 × 64
# Each part, back to front: its points, and its colour on a light and on a dark background.
PARTS = (
    ((15, 8, 4, 56, 15, 56), "#13224a", "#ffffff"),
    ((15, 8, 15, 56, 32, 44), "#3f63b5", "#9db6ea"),
    ((49, 8, 32, 44, 49, 56), "#8fa9dd", "#5d7fc9"),
    ((49, 8, 49, 56, 60, 56), "#13224a", "#ffffff"),
)
DOT = (32, 19, 6, "#e0a81c", "#f3d34a")  # the middle, the radius, the colours


def draw(canvas, size: float, dark: bool) -> list:
    """The mark on a Tk canvas, `size` pixels wide; returns the items drawn."""
    scale = size / SIDE
    items = [canvas.create_polygon(*(p * scale for p in points), fill=on_dark if dark else on_light, outline="")
             for points, on_light, on_dark in PARTS]
    x, y, r, on_light, on_dark = DOT
    items.append(canvas.create_oval((x - r) * scale, (y - r) * scale, (x + r) * scale, (y + r) * scale,
                                    fill=on_dark if dark else on_light, outline=""))
    return items
