"""The tests on a computer with no screen (the Linux runners of GitHub), checked on any computer: the run is started
again with no_screen.py, where no Tk window can open. A window test must then be skipped, never fail or stop the run:
conftest.py once skipped "outside of a test" while has_screen() was asked as the files were read, and 35 test files
failed to load there and only there."""

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CORE = ROOT / "core"


def _pytest_without_a_screen(*args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(CORE)] + [p for p in [env.get("PYTHONPATH")] if p])
    env.pop("PYTEST_ADDOPTS", None)
    return subprocess.run([sys.executable, "-m", "pytest", "-p", "LocalExtraction.tests.no_screen",
                           "-p", "no:cacheprovider", "-q", *args],
                          cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)


class NoScreenTests(unittest.TestCase):

    def test_every_test_file_loads_without_a_screen(self):
        run = _pytest_without_a_screen("--collect-only")
        self.assertEqual(run.returncode, 0, run.stdout[-3000:] + run.stderr[-2000:])
        self.assertNotIn("error", run.stdout.splitlines()[-1])

    def test_a_window_test_is_skipped_without_a_screen(self):
        run = _pytest_without_a_screen("-rs", "core/LocalExtraction/tests/test_tk_roots.py",
                                       "core/LocalExtraction/tests/test_folder_row.py")
        self.assertEqual(run.returncode, 0, run.stdout[-3000:] + run.stderr[-2000:])
        self.assertIn("skipped", run.stdout)
        self.assertNotIn("failed", run.stdout)


if __name__ == "__main__":
    unittest.main()
