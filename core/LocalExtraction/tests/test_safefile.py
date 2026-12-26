"""A saved file is on the disk before it takes the old one's place."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from LocalExtraction.exporter import _write_atomically
from LocalExtraction.safefile import put_in_place


class SafeFile(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "papers.csv"
        self.path.write_text("old", encoding="utf-8")
        self.part = Path(f"{self.path}.part")

    def test_the_content_goes_to_the_disk_before_the_name(self):
        self.part.write_text("new", encoding="utf-8")
        done = []
        fsync, replace = os.fsync, os.replace
        with mock.patch("os.fsync", side_effect=lambda f: (done.append("content"), fsync(f))), \
                mock.patch("os.replace", side_effect=lambda a, b: (done.append("name"), replace(a, b))):
            put_in_place(self.part, self.path)
        self.assertEqual(done, ["content", "name"])
        self.assertEqual(self.path.read_text(encoding="utf-8"), "new")
        self.assertFalse(self.part.exists())

    def test_a_folder_that_cannot_be_asked_still_saves(self):
        self.part.write_text("new", encoding="utf-8")
        with mock.patch("os.fsync", side_effect=OSError("not supported")):
            put_in_place(self.part, self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "new")

    def test_the_tables_are_saved_this_way(self):
        with mock.patch("LocalExtraction.exporter.put_in_place", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                _write_atomically(str(self.path), lambda part: Path(part).write_text("new", encoding="utf-8"))
        self.assertEqual(self.path.read_text(encoding="utf-8"), "old")


if __name__ == "__main__":
    unittest.main()
