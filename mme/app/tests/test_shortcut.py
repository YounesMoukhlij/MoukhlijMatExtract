# mme/app/tests/test_shortcut.py
"""The program among those of the computer, on Windows and Linux. The real menus are never touched."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mme.app import hub, shortcut


class ShortcutTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp()) / "Zoé d'Arc & Co 電池 يونس"
        self.base.mkdir()
        self.addCleanup(shutil.rmtree, self.base.parent, True)

    def test_the_entry_of_a_linux_desktop(self):
        made = shortcut.build("linux", self.base / "menu", self.base / "icons", "/home/zoé d/50%/$x/python")
        said = dict(line.split("=", 1) for line in made.read_text(encoding="utf-8").splitlines() if "=" in line)
        self.assertEqual((said["Name"], said["Terminal"], said["StartupWMClass"]), ("MoukhlijMatExtract", "false", "MoukhlijMatExtract"))
        self.assertEqual(said["Exec"], '"/home/zoé d/50%%/\\\\$x/python" -m mme.app')
        self.assertTrue(Path(said["Icon"]).is_file())

    @unittest.skipUnless(shutil.which("desktop-file-validate"), "the checker of desktop files is not installed")
    def test_the_entry_follows_the_standard(self):
        made = shortcut.build("linux", self.base / "menu", self.base / "icons")
        said = subprocess.run(["desktop-file-validate", str(made)], capture_output=True, text=True)
        self.assertEqual((said.returncode, said.stdout), (0, ""))

    @unittest.skipUnless(os.name == "nt", "a Windows shortcut")
    def test_a_real_windows_shortcut(self):
        made = shortcut.build("win32", self.base, self.base / "icons")
        self.assertTrue(made.is_file())
        plain = self.base.parent / "plain.lnk"  # (WScript.Shell cannot read a path in another alphabet)
        shutil.copy(made, plain)
        read = "$l = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK); $l.TargetPath; $l.Arguments"
        said = subprocess.run(["powershell.exe", "-NoProfile", "-Command", read], env={**os.environ, "LNK": str(plain)},
                              capture_output=True, text=True).stdout.splitlines()
        self.assertTrue(Path(said[0]).is_file(), said)
        self.assertEqual((Path(said[0]).name.lower(), said[1]), ("pythonw.exe", "-m mme.app"))

    @unittest.skipUnless(os.name == "nt", "the folders of Windows")
    def test_the_start_menu_and_the_desktop_are_found(self):
        from mme.app import windows_link
        self.assertTrue(windows_link.folder("Desktop").is_dir())
        self.assertEqual(windows_link.folder("Programs").name, "Programs")

    def test_windows_gets_one_in_the_start_menu_and_one_on_the_desktop(self):
        from mme.app import windows_link
        with mock.patch.object(windows_link, "folder", side_effect=lambda name: self.base / name), \
                mock.patch.object(windows_link, "write") as write:
            made = shortcut.build("win32", icons=self.base / "icons")
        self.assertEqual([call.args[0].parent.name for call in write.call_args_list], ["Programs", "Desktop"])
        self.assertEqual(made, self.base / "Programs" / "MoukhlijMatExtract.lnk")
        self.assertTrue((self.base / "icons" / "MoukhlijMatExtract.ico").is_file())

    def test_a_windows_that_refuses_is_said(self):
        from mme.app import windows_link
        with mock.patch.object(windows_link, "write", side_effect=OSError("Access denied")), \
                self.assertRaisesRegex(RuntimeError, "Access denied"):
            shortcut.build("win32", self.base, self.base / "icons")

    def test_install_app_makes_it_elsewhere_than_on_a_mac(self):
        for platform in ("win32", "linux"):
            with mock.patch.object(hub.sys, "platform", platform), mock.patch("builtins.print"), \
                    mock.patch.object(shortcut, "build", return_value=Path("/menu/entry")) as made:
                hub.main(["--install-app"])
            made.assert_called_once()


if __name__ == "__main__":
    unittest.main()
