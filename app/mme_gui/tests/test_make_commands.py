# mme_gui/tests/test_make_commands.py
"""The make commands explained: every target of the Makefile, so that the Process flow and the Manual never fall
behind it."""

import re
import unittest

from mme_gui import make_commands as guide
from mme_gui.manual import ROOT


def makefile_targets() -> set:
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    phony = re.search(r"(?m)^\.PHONY:((?:.*\\\n)*.*)$", text).group(1)
    return set(phony.replace("\\", " ").split())


class ContentTests(unittest.TestCase):
    def test_every_make_target_is_explained(self):
        explained = set(guide.BY_TARGET)
        self.assertEqual(makefile_targets() - explained, set(), "explain these in mme_gui/make_commands.py")
        self.assertEqual(explained - makefile_targets(), set(), "no longer in the Makefile")

    def test_every_command_says_what_and_why(self):
        for command in guide.COMMANDS:
            with self.subTest(target=command.target):
                self.assertTrue(command.what.strip() and command.why.strip())
                self.assertIn(command.stage, guide.STAGE)
                self.assertTrue(command.command.startswith(f"make {command.target}"))


if __name__ == "__main__":
    unittest.main()
