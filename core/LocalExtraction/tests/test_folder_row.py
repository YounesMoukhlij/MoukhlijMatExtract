# LocalExtraction/tests/test_folder_row.py
"""The list button of a file row: it lists the files of that kind in the folder Browse… opens, and takes one in a click."""

import os
import tempfile
import unittest

from LocalExtraction.tests.test_gui import has_screen, tk


@unittest.skipUnless(has_screen(), "the window needs a screen")
class FileChoicesTests(unittest.TestCase):
    def setUp(self):
        from LocalExtraction.gui.widgets import FolderRow
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.folder = tempfile.mkdtemp()
        for name in ("sse.yaml", "Anode.YML", "notes.txt", ".hidden.yaml"):
            open(os.path.join(self.folder, name), "w").close()
        os.mkdir(os.path.join(self.folder, "dir.yaml"))
        self.changed = []
        self.row = FolderRow(self.root, "Job file:", os.path.join(self.folder, "sse.yaml"), pick="file",
                             file_types=[("Job file", "*.yaml *.yml")], on_change=lambda: self.changed.append(1))

    def labels(self):
        menu = self.row._menu
        self.row._fill_choices()
        return [menu.entrycget(i, "label") for i in range(menu.index("end") + 1) if menu.type(i) != "separator"]

    def test_the_job_files_of_the_folder_are_listed_and_nothing_else(self):
        self.assertEqual([os.path.basename(p) for p in self.row.files()], ["Anode.YML", "sse.yaml"])
        self.assertEqual(self.labels(), ["Anode.YML", "sse.yaml", "Browse…"])

    def test_picking_one_takes_it(self):
        self.labels()
        self.row._menu.invoke(0)
        self.assertEqual(os.path.realpath(self.row.get()), os.path.realpath(os.path.join(self.folder, "Anode.YML")))
        self.assertEqual(self.changed, [1])

    def test_a_folder_that_cannot_be_read_says_so(self):
        self.row.set(os.path.join(self.folder, "gone", "job.yaml"))
        self.assertEqual(self.row.files(), [])
        self.assertTrue(self.labels()[0].startswith("No such file in"))

    def test_the_button_names_the_file_chosen(self):
        self.assertEqual(self.row.choices.cget("text"), "sse.yaml")
        self.labels()
        self.row._menu.invoke(0)  # picked in the list
        self.assertEqual(self.row.choices.cget("text"), "Anode.YML")
        self.row.var.set(os.path.join(self.folder, "typed.yaml"))  # typed in, or set by Browse…
        self.assertEqual(self.row.choices.cget("text"), "typed.yaml")
        self.row.set("")
        self.assertEqual(self.row.choices.cget("text"), "Choose…")
        self.row.set("a_very_long_name_for_a_job_file_indeed.yaml")
        self.assertEqual(self.row.choices.cget("text"), "a_very_long_name_for_a_job_…")

    def test_folders_that_belong_together_are_submenus_whichever_holds_the_file(self):
        from LocalExtraction.gui.widgets import FolderRow
        for domain, name in (("electrolyte", "garnet.yaml"), ("anode", "anode_silicon.yaml")):
            os.mkdir(os.path.join(self.folder, domain))
            open(os.path.join(self.folder, domain, name), "w").close()
        self.row = FolderRow(self.root, "Job file:", os.path.join(self.folder, "electrolyte", "garnet.yaml"), pick="file",
                             file_types=[("Job file", "*.yaml *.yml")], folders=("electrolyte", "cathode", "anode"),
                             on_change=lambda: self.changed.append(1))
        listed = ["electrolyte", "anode", "Anode.YML", "sse.yaml", "Browse…"]  # cathode: no such folder here
        self.assertEqual(self.labels(), listed)
        self.row._submenus[1].invoke(0)
        self.assertEqual(os.path.realpath(self.row.get()),
                         os.path.realpath(os.path.join(self.folder, "anode", "anode_silicon.yaml")))
        self.assertEqual(self.changed, [1])
        self.assertEqual(self.labels(), listed)  # the same list from the other folder, and from beside them
        self.row.set(os.path.join(self.folder, "sse.yaml"))
        self.assertEqual(self.labels(), listed)

    def test_a_folder_row_has_no_list(self):
        from LocalExtraction.gui.widgets import FolderRow
        self.assertIsNone(FolderRow(self.root, "Results folder:", self.folder).choices)


if __name__ == "__main__":
    unittest.main()


class ShortPathTests(unittest.TestCase):
    def test_a_path_on_another_drive_is_taken_as_it_is(self):
        from unittest import mock
        from LocalExtraction.gui.widgets import short_path
        path = os.path.join(tempfile.gettempdir(), "job.yaml")
        # Windows: the project on D:, the file on C: — relpath raises instead of answering
        with mock.patch("os.path.relpath", side_effect=ValueError("path is on mount 'C:', start on mount 'D:'")):
            self.assertEqual(short_path(path), path)

    def test_a_path_inside_the_working_folder_is_shown_the_short_way(self):
        from LocalExtraction.gui.widgets import short_path
        self.assertEqual(short_path(os.path.join(os.getcwd(), "configs", "sse.yaml")), os.path.join("configs", "sse.yaml"))
