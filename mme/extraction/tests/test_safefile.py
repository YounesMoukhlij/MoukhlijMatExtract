"""A saved file is on the disk before it takes the old one's place."""

import contextlib
import errno
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from mme.extraction.exporter import _write_atomically
from mme.extraction import safefile
from mme.extraction.safefile import put_in_place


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

    def test_a_folder_is_tried_before_the_work_and_nothing_stays_in_it(self):
        folder = self.path.parent / "new" / "results"
        safefile.try_writing(folder)
        self.assertEqual(list(folder.iterdir()), [])
        refused = PermissionError(errno.EACCES, "Permission denied", "the file tried")
        with mock.patch("builtins.open", side_effect=refused), self.assertRaises(PermissionError) as said:
            safefile.try_writing(folder)
        self.assertEqual((said.exception.errno, said.exception.filename), (errno.EACCES, str(folder)))

    def test_a_folder_that_cannot_be_asked_still_saves(self):
        self.part.write_text("new", encoding="utf-8")
        with mock.patch("os.fsync", side_effect=OSError("not supported")):
            put_in_place(self.part, self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "new")

    def test_the_tables_are_saved_this_way(self):
        with mock.patch("mme.extraction.exporter.put_in_place", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                _write_atomically(str(self.path), lambda part: Path(part).write_text("new", encoding="utf-8"))
        self.assertEqual(self.path.read_text(encoding="utf-8"), "old")


@contextlib.contextmanager
def open_in_excel(path):
    """The file held as Windows holds one that a program has open: really, there; elsewhere, the two calls that Windows
    refuses are refused."""
    path = str(path)
    if os.name == "nt":
        with open(path, "rb"):
            yield
        return
    replace, rename = os.replace, os.rename

    def refused(call):
        def moved(source, target):
            for one in (str(source), str(target)):
                if one == path or (os.path.isdir(one) and path.startswith(one + os.sep)):
                    raise PermissionError(13, "The process cannot access the file because it is being used by another process")
            return call(source, target)
        return moved
    with mock.patch.object(safefile, "WINDOWS", True), mock.patch("os.replace", refused(replace)), \
            mock.patch("os.rename", refused(rename)):
        yield


class TextOfAnyProgram(unittest.TestCase):
    """A job file, the keys or a list of DOIs is read whatever program saved it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "list.csv"

    def test_notepad_powershell_and_the_others(self):
        text = "nom: clé d’été\nautre: 2\n"
        for encoding in ("utf-8", "utf-8-sig", "utf-16", "cp1252"):
            self.path.write_bytes(text.replace("\n", "\r\n").encode(encoding))
            self.assertEqual(safefile.text_of(self.path), text, encoding)
        self.path.write_bytes(b"\xff\x81 damaged")  # no text at all: read as far as it goes, never an error
        self.assertIn("damaged", safefile.text_of(self.path))

    def test_a_list_saved_from_a_spreadsheet_in_another_language(self):
        rows = [{"doi": "10.1000/a", "title": "Conductivité, mesurée"}, {"doi": "10.1000/b", "title": ""}]
        for mark, encoding in ((",", "utf-8"), (";", "cp1252"), ("\t", "utf-16")):
            lines = ["doi" + mark + "title", f'10.1000/a{mark}"Conductivité, mesurée"', f"10.1000/b{mark}"]
            self.path.write_bytes("\r\n".join(lines).encode(encoding))
            self.assertEqual(safefile.rows_of(self.path), rows, encoding)


class OpenInExcel(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)

    def file(self, name, text="old"):
        path = self.base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_a_file_held_for_a_moment_is_replaced_once_let_go(self):
        path, part = self.file("a.csv"), self.file("a.csv.part", "new")
        held, let_go = threading.Event(), threading.Event()

        def excel():
            with open_in_excel(path):
                held.set()
                let_go.wait(5)
        # Windows until the end: the file may be let go of between the refusal and the look at the system.
        with mock.patch.object(safefile, "WINDOWS", True):
            program = threading.Thread(target=excel)
            program.start()
            held.wait(5)
            threading.Timer(0.4, let_go.set).start()
            safefile.replace(part, path)
            program.join()
        self.assertEqual(path.read_text(encoding="utf-8"), "new")

    def test_a_file_that_stays_open_is_named(self):
        path, part = self.file("a.csv"), self.file("a.csv.part", "new")
        with open_in_excel(path), self.assertRaisesRegex(PermissionError, r"a\.csv cannot be replaced: open in another program"):
            safefile.replace(part, path, 0.3)
        self.assertEqual(path.read_text(encoding="utf-8"), "old")

    def test_a_database_is_saved_whole_or_not_at_all(self):
        from .test_append import paper
        from mme.extraction.exporter import StrictExporter
        from mme.extraction import folderlock
        out = self.base / "db"
        StrictExporter(str(out)).export([paper("a.pdf")], excel=False)

        def files():  # but the lock, which says since when the folder is written
            return {path.name: path.read_bytes() for path in out.iterdir() if path.name != folderlock.NAME}
        before = files()
        with open_in_excel(out / "materials.csv"), \
                mock.patch("mme.extraction.exporter.until_free", lambda paths: safefile.until_free(paths, 0.3)):
            with self.assertRaises(PermissionError):
                StrictExporter(str(out)).export([paper("b.pdf")], excel=False)
        self.assertEqual(files(), before)

    def test_the_wait_says_which_file_to_close(self):
        path = self.file("ionic_conductivity.csv")
        with open_in_excel(path), self.assertLogs(level="WARNING") as said, self.assertRaises(PermissionError), \
                mock.patch.object(safefile, "MOMENT", 0.1):
            safefile.until_free([path], 0.3)
        self.assertIn("close ionic_conductivity.csv, open in another program", said.output[0])

    def test_a_rebuild_moves_every_file_or_none(self):
        from mme.extraction.exporter import StrictExporter
        for name in ("materials.csv", "papers.csv"):
            self.file(name)
        with open_in_excel(self.base / "papers.csv"), mock.patch("mme.extraction.exporter.MOMENT", 0.1):
            with self.assertRaises(PermissionError):
                StrictExporter.archive(str(self.base))
        self.assertEqual(sorted(path.name for path in self.base.glob("[!.]*")), ["materials.csv", "papers.csv"])

    def folders(self):
        self.file("results/kept.csv")
        self.file("results/gone/gone.csv")
        self.file(".new/kept.csv", "new")
        self.file(".new/more/more.csv", "new")
        return self.base / ".new", self.base / "results"

    def listed(self, folder):
        return {path.relative_to(folder).as_posix(): path.read_text(encoding="utf-8") for path in folder.rglob("*") if path.is_file()}

    def test_a_folder_takes_the_place_of_the_previous_one(self):
        staging, target = self.folders()
        safefile.put_folder_in_place(staging, target)
        self.assertEqual(self.listed(target), {"kept.csv": "new", "more/more.csv": "new"})
        self.assertEqual([path.name for path in self.base.iterdir()], ["results"])

    def test_a_folder_with_a_file_open_stays_as_it_was(self):
        staging, target = self.folders()
        before = self.listed(target)
        with open_in_excel(target / "gone" / "gone.csv"), mock.patch.object(safefile, "MOMENT", 0.2):
            with self.assertRaisesRegex(PermissionError, "gone.csv"):
                safefile.put_folder_in_place(staging, target)
        self.assertEqual(self.listed(target), before)

    def test_a_folder_that_is_itself_open_is_filled_file_by_file(self):
        staging, target = self.folders()
        rename = os.rename

        def refused(source, to):
            if str(source) == str(target) and str(to) != str(target):
                raise PermissionError(13, "in use")
            return rename(source, to)
        with mock.patch.object(safefile, "WINDOWS", True), mock.patch("os.rename", refused):
            safefile.put_folder_in_place(staging, target)
        self.assertEqual(self.listed(target), {"kept.csv": "new", "more/more.csv": "new"})
        self.assertFalse(staging.exists() or (target / "gone").exists())

    def test_elsewhere_a_refusal_is_said_at_once(self):
        path, part = self.file("a.csv"), self.file("a.csv.part", "new")
        began = time.monotonic()
        with mock.patch.object(safefile, "WINDOWS", False), mock.patch("os.replace", side_effect=PermissionError(1, "no")):
            with self.assertRaises(PermissionError):
                safefile.replace(part, path)
        self.assertLess(time.monotonic() - began, 1)


if __name__ == "__main__":
    unittest.main()
