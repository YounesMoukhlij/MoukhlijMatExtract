# mme/app/tests/test_make_commands.py
"""The make commands explained: every target of the Makefile, so that the Process flow and the Manual never fall
behind it."""

import re
import unittest

from mme.app import make_commands as guide
from mme.app.commands import PARTS
from mme.app.manual import COMMANDS, ROOT, read_all


def makefile_targets() -> set:
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    phony = re.search(r"(?m)^\.PHONY:((?:.*\\\n)*.*)$", text).group(1)
    return set(phony.replace("\\", " ").split())


class ContentTests(unittest.TestCase):
    def test_every_make_target_is_explained(self):
        explained = set(guide.BY_TARGET)
        self.assertEqual(makefile_targets() - explained, set(), "explain these in mme/app/make_commands.py")
        self.assertEqual(explained - makefile_targets(), set(), "no longer in the Makefile")

    def test_every_command_says_what_and_why(self):
        for command in guide.COMMANDS:
            with self.subTest(target=command.target):
                self.assertTrue(command.what.strip() and command.why.strip())
                self.assertIn(command.stage, guide.STAGE)
                self.assertTrue(command.command.startswith(f"make {command.target}"))

    def test_the_installed_commands_exist_with_their_options(self):
        """Each `mme …` form names a part of the program, and only options its own --help lists."""
        self.assertEqual(set(guide.INSTALLED) - set(guide.BY_TARGET), set())
        known = {(c.module, c.args[:1]): c for c in COMMANDS}
        futures = read_all()
        for target, line in guide.INSTALLED.items():
            with self.subTest(command=line):
                program, *words = line.split()
                self.assertEqual(program, "mme")
                if words[0] in ("commands", "help", "--version", "--help"):
                    continue
                module, _ = PARTS[words[0]]
                sub = tuple(words[1:2]) if (module, tuple(words[1:2])) in known and len(words) > 1 else None
                command = known[(module, sub)] if sub else next(c for (m, _), c in known.items() if m == module)
                ok, text = futures[command].result(timeout=90)
                self.assertTrue(ok, text)
                for option in [word for word in words if word.startswith("--")]:
                    self.assertIn(option, text)


if __name__ == "__main__":
    unittest.main()
