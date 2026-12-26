# mme/extraction/tests/test_open_path.py
"""A file opens with the system's own program on macOS, Windows and Linux, and where none can its place is said."""

import unittest
from unittest import mock

from mme.extraction.gui import widgets


class OpenPath(unittest.TestCase):
    def on(self, platform, name, which=None, startfile=None):
        """The programs started, and what was said, on that system."""
        with mock.patch.object(widgets.sys, "platform", platform), mock.patch.object(widgets.os, "name", name), \
                mock.patch.object(widgets.shutil, "which", side_effect=which or (lambda tool: None)), \
                mock.patch.object(widgets.os, "startfile", startfile or mock.Mock(), create=True), \
                mock.patch.object(widgets.subprocess, "Popen") as started, \
                mock.patch.object(widgets.messagebox, "showinfo") as said:
            widgets.open_path(self.path)
        return [call.args[0] for call in started.call_args_list], said.call_args_list

    def setUp(self):
        self.path = "/results/report.md"

    def test_macos(self):
        self.assertEqual(self.on("darwin", "posix"), ([["open", self.path]], []))

    def test_linux_with_either_tool(self):
        self.assertEqual(self.on("linux", "posix", lambda tool: "/usr/bin/" + tool)[0], [["xdg-open", self.path]])
        self.assertEqual(self.on("linux", "posix", lambda tool: tool if tool == "gio" else None)[0], [["gio", "open", self.path]])

    def test_linux_without_a_tool_says_where_the_file_is(self):
        started, said = self.on("linux", "posix")
        self.assertEqual(started, [])
        self.assertIn(self.path, said[0].args[1])

    def test_windows_without_a_program_for_the_file(self):
        error = OSError("no association")
        error.winerror = 1155
        self.assertEqual(self.on("win32", "nt", startfile=mock.Mock(side_effect=error))[0], [["notepad.exe", self.path]])
        self.path = "/results/database.xlsx"
        self.assertEqual(self.on("win32", "nt", startfile=mock.Mock(side_effect=error))[0],
                         [["rundll32.exe", "shell32.dll,OpenAs_RunDLL", self.path]])

    def test_windows_with_a_file_that_is_gone(self):
        started, said = self.on("win32", "nt", startfile=mock.Mock(side_effect=FileNotFoundError(2, "gone")))
        self.assertEqual(started, [])
        self.assertIn("not there any more", said[0].args[1])


if __name__ == "__main__":
    unittest.main()
