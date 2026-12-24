# scripts/make_icon.py
"""Draws the program's icon, LocalExtraction/gui/assets/mme_icon.png (512 × 512), from brand/mme-icon.svg, with the
margins of a macOS icon. Run it again when the drawing changes.

    python scripts/make_icon.py"""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "brand" / "mme-icon.svg"
OUT = ROOT / "core" / "LocalExtraction" / "gui" / "assets" / "mme_icon.png"
SIZE, SCALE = 512, 4   # drawn 4 times larger, then reduced: smooth edges
MARGIN = 0.10          # macOS draws an application's icon on 80 % of its square


def points(path: str) -> list:
    """The corners of a path of straight lines (M, L, H and V, absolute or relative, and Z)."""
    out, x, y = [], 0.0, 0.0
    for command, numbers in re.findall(r"([A-Za-z])([^A-Za-z]*)", path):
        if command in "Zz":
            continue
        if command not in "MmLlHhVv":
            raise ValueError(f"{SOURCE.name}: a path with “{command}” is not a figure of straight lines")
        given = [float(n) for n in re.findall(r"-?\d*\.?\d+", numbers)]
        step = 1 if command in "HhVv" else 2
        for i in range(0, len(given), step):
            dx, dy = (given[i], None) if command in "Hh" else (None, given[i]) if command in "Vv" else given[i:i + 2]
            relative = command.islower()
            x = x if dx is None else dx + (x if relative else 0)
            y = y if dy is None else dy + (y if relative else 0)
            out.append((x, y))
    return out


def main() -> Path:
    big = SIZE * SCALE
    root = ET.parse(SOURCE).getroot()
    side = float(root.get("viewBox").split()[2])
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    canvas = ImageDraw.Draw(image)

    def draw(node, move: tuple, scale: float) -> None:
        transform = node.get("transform", "")
        shift, zoom = re.search(r"translate\(([^)]*)\)", transform), re.search(r"scale\(([^)]*)\)", transform)
        if shift:
            dx, dy = (float(n) for n in re.split(r"[ ,]+", shift.group(1).strip()))
            move = (move[0] + dx * scale, move[1] + dy * scale)
        if zoom:
            scale *= float(zoom.group(1))
        at = lambda px, py: (move[0] + px * scale, move[1] + py * scale)  # noqa: E731
        kind, fill = node.tag.rsplit("}", 1)[-1], node.get("fill")
        if kind == "rect":
            canvas.rounded_rectangle((*at(0, 0), *at(float(node.get("width")), float(node.get("height")))),
                                     radius=float(node.get("rx", 0)) * scale, fill=fill)
        elif kind == "path":
            canvas.polygon([at(*p) for p in points(node.get("d"))], fill=fill)
        elif kind == "circle":
            x, y, r = (float(node.get(name)) for name in ("cx", "cy", "r"))
            canvas.ellipse((*at(x - r, y - r), *at(x + r, y + r)), fill=fill)
        for child in node:
            draw(child, move, scale)
    draw(root, (big * MARGIN, big * MARGIN), big * (1 - 2 * MARGIN) / side)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    image.resize((SIZE, SIZE), Image.LANCZOS).save(OUT, optimize=True)
    return OUT


if __name__ == "__main__":
    print(f"Wrote {main()}")
