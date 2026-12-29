"""The extraction is the lowest part: the others are built on it. A module of it that imports one of them makes a circle,
which breaks as soon as an import moves. Only its windows, which open the others, may."""
import ast
import unittest
from pathlib import Path

import mme

ROOT = Path(mme.__file__).parent
# What each part may import of the others. The windows (gui/, gui.py) and the commands that open them stand above all.
BELOW = {
    "home": {"extraction"},
    "extraction": {"home"},  # the manuals and job files put in the project's folder
    "web": {"extraction", "home"},
    "classification": {"extraction", "web", "datasets"},  # each branch of by_property/ is a dataset
    "ranking": {"extraction", "classification", "web"},   # web: the Materials Project is asked through its client
    "evaluation": {"extraction", "web"},
    "datasets": {"extraction", "classification", "ranking"},
}


def imported(path: Path):
    """(the part of the program, the line) of every import of another part, those made inside a function too."""
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else \
            [f"{node.module}.{alias.name}" if node.module == "mme" else node.module or ""
             for alias in node.names] if isinstance(node, ast.ImportFrom) and not node.level else []
        for name in names:
            parts = name.split(".")
            if parts[0] == "mme" and len(parts) > 1:
                yield parts[1], node.lineno


class Layers(unittest.TestCase):
    def test_no_part_imports_one_built_on_it(self):
        wrong = []
        for part, below in BELOW.items():
            for path in sorted((ROOT / part).rglob("*.py")):
                inside = path.relative_to(ROOT / part)
                if {"tests", "gui"} & set(inside.parts) or inside.name in ("gui.py", "__main__.py"):
                    continue
                wrong += [f"{path.relative_to(ROOT)}:{line} imports mme.{other}" for other, line in imported(path)
                          if other in BELOW.keys() | {"app"} and other not in below | {part}]
        self.assertEqual(wrong, [])


if __name__ == "__main__":
    unittest.main()
