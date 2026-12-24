# LocalExtraction/tests/test_runname.py
"""Started from a terminal, a window runs under the name MME (runname.py)."""

import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from LocalExtraction import runname


class Terminal(io.StringIO):
    def isatty(self):
        return True


class CommandLineTests(unittest.TestCase):
    def test_only_the_programs_own_commands_are_started_again(self):
        for line in (["python", "-m", "mme_gui"], ["python", "/x/bin/mme-gui"], ["python", "-P", "-m", "WebScraping", "gui"],
                     ["python", "-X", "dev", "-m", "LocalExtraction", "gui"], ["python", "core/SelectingTopMaterial", "gui"]):
            self.assertTrue(runname.ours(line), line)
        for line in (["python"], ["python", "-c", "import mme_gui"], ["python", "-m", "pytest", "core/LocalExtraction"],
                     ["python", "-m", "unittest", "mme_gui"], ["python", "/x/bin/pytest"], ["python", "my_script.py"]):
            self.assertFalse(runname.ours(line), line)


@unittest.skipIf(sys.platform == "win32", "Windows: a program cannot replace itself")
class StartedAgainTests(unittest.TestCase):
    LINE = ["python", "-P", "-m", "mme_gui", "--option"]

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("MME_NAMED", None)

    def test_the_same_command_through_the_link(self):
        execute, path = mock.Mock(), self.folder / "MME"
        with mock.patch.object(runname, "link", return_value=path), mock.patch.object(runname, "works", return_value=True), \
                mock.patch.object(sys, "executable", "/x/bin/python"):
            runname.run_as_mme(self.LINE, execute=execute)
        (program, arguments, environment), _ = execute.call_args
        self.assertEqual((program, arguments), (str(path), [str(path), "-P", "-m", "mme_gui", "--option"]))
        self.assertEqual(environment["MME_NAMED"], "1")

    def test_when_nothing_is_done(self):
        execute = mock.Mock()
        with mock.patch.object(runname, "link", return_value=self.folder / "MME") as link, \
                mock.patch.object(runname, "works", return_value=True) as works:
            runname.run_as_mme(self.LINE, platform="win32", execute=execute)
            runname.run_as_mme(["python", "-m", "pytest"], execute=execute)
            for executable in ("/x/app/MME", "/A/MoukhlijMatExtract.app/Contents/MacOS/python"):
                with mock.patch.object(sys, "executable", executable):
                    runname.run_as_mme(self.LINE, execute=execute)
            with mock.patch.dict(os.environ, {"MME_NAMED": "1"}), mock.patch.object(sys, "executable", "/x/bin/python"):
                runname.run_as_mme(self.LINE, execute=execute)
            with mock.patch.object(sys, "executable", "/x/bin/python"):
                works.return_value = False  # the link does not find the same packages
                runname.run_as_mme(self.LINE, execute=execute)
                link.side_effect = PermissionError("read-only")
                runname.run_as_mme(self.LINE, execute=execute)
        execute.assert_not_called()

    def test_a_link_to_another_python_is_brought_up_to_date(self):
        (self.folder / "MME").symlink_to("/nowhere/python3.9")
        self.assertFalse(runname.link(self.folder) != self.folder / "MME")
        self.assertEqual(os.readlink(self.folder / "MME"), os.path.realpath(sys.executable))
        self.assertEqual([p.name for p in self.folder.iterdir()], ["MME"])

    def test_a_link_beside_the_environment_finds_its_packages(self):
        """The real thing, in a small environment of its own: the same program, the same packages, named MME."""
        environment = self.folder / "env"
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(environment)], check=True, timeout=60)
        package = next((environment / "lib").glob("python*")) / "site-packages" / "mme_gui"
        package.mkdir()
        core = Path(runname.__file__).resolve().parents[1]
        (package / "__main__.py").write_text(
            f"import sys\nsys.path.append({str(core)!r})\nfrom LocalExtraction.runname import run_as_mme\nrun_as_mme()\n"
            "import os\nprint(os.path.basename(sys.executable), os.path.samefile(sys.prefix, sys.argv[1]), sys.argv[2:])\n")
        run = subprocess.run([str(environment / "bin" / "python"), "-m", "mme_gui", str(environment), "a b"],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(run.stdout.strip(), "MME True ['a b']", run.stderr)


class TerminalTests(unittest.TestCase):
    def test_the_tab_is_named_and_given_back(self):
        terminal = Terminal()
        with mock.patch.object(runname.atexit, "register") as at_exit, mock.patch.dict(os.environ, {"TERM": "xterm"}):
            self.assertTrue(runname.title_terminal(terminal))
        self.assertEqual(terminal.getvalue(), "\033]0;MME\007")
        at_exit.call_args.args[0]()
        self.assertTrue(terminal.getvalue().endswith("\033]0;\007"))

    def test_nothing_is_written_to_a_file_or_a_pipe(self):
        pipe = io.StringIO()
        self.assertFalse(runname.title_terminal(pipe))
        self.assertEqual(pipe.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
