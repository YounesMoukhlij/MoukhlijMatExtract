# mme/extraction/tests/test_totals.py
"""The Summary of 1 · Local extraction: how many PDFs were extracted, read with no data, damaged, not read yet — counted
from the records the Tracking window reads; how many values of each property the database holds; the counts add up;
the window and its button. Offline."""

import csv
import os
import time
import unittest

from mme.extraction import totals
from mme.extraction.tests.test_append import make_pdf
from mme.extraction.tests.test_gui import has_screen
from mme.extraction.tests.test_tracking import Folder


class CountTests(Folder):
    def sections(self):
        return totals.local_sections(self.pdfs, self.out)

    def test_each_pdf_is_counted_once_where_it_stands(self):
        section, values = self.sections()  # the local part: the extraction, then the values of its database
        self.assertEqual((section.title, values.title), ("Extraction", "Values in the database"))
        counts = {item.label: item.count for item in section.items}
        self.assertEqual(counts, {totals.EXTRACTED: 1, totals.NO_DATA: 1, totals.DAMAGED: 1, totals.FAILED: 0,
                                  totals.COPIES: 0, totals.NOT_READ: 0})
        self.assertEqual(section.total, 3)

    def test_a_new_pdf_is_not_read_yet_and_a_deleted_damaged_one_is_gone(self):
        make_pdf(os.path.join(self.pdfs, "new.pdf"), "Sodium conductors", formula="Na3PS4", doi="10.1234/new.2024")
        section = self.sections()[0]
        self.assertEqual(section.count(totals.NOT_READ), 1)
        self.assertEqual(section.total, 4)
        os.remove(os.path.join(self.pdfs, "broken.pdf"))  # nothing left to do about it
        section = self.sections()[0]
        self.assertEqual(section.count(totals.DAMAGED), 0)
        self.assertEqual(section.total, 3)

    def test_an_extracted_pdf_deleted_since_still_counts(self):
        os.remove(os.path.join(self.pdfs, "good.pdf"))
        section = self.sections()[0]
        self.assertEqual(section.count(totals.EXTRACTED), 1)
        extracted = next(item for item in section.items if item.label == totals.EXTRACTED)
        self.assertIn("1 of them with the PDF deleted since", extracted.note)

    def test_nothing_extracted_yet(self):
        section, values = totals.local_sections(self.pdfs, os.path.join(self.root, "nowhere"))
        self.assertEqual(section.count(totals.NOT_READ), 3)
        self.assertEqual(section.count(totals.EXTRACTED), 0)
        self.assertEqual(values.total, 0)
        self.assertIn("None in the database yet", values.items[0].note)

    def test_the_values_of_each_property(self):
        values = self.sections()[1]
        self.assertEqual([item.label for item in values.items],
                         ["Activation energy", "Ionic conductivity", "Electronic conductivity", "Diffusion coefficient"])
        for (label, name, column, unit), item in zip(totals.PROPERTIES, values.items):
            path = os.path.join(self.out, name)
            with open(path, encoding="utf-8-sig", newline="") as f:
                table = list(csv.DictReader(f))
            self.assertEqual(item.count, len(table), label)  # every row of the table is a value
        self.assertGreater(values.count("Activation energy"), 0)
        ea = values.items[0]
        self.assertIn("From 1 paper(s)", ea.note)  # only good.pdf has values
        self.assertIn(" eV", ea.note)  # its median
    def test_the_text_and_the_shares(self):
        text = totals.as_text("1 · Local extraction", self.sections())
        self.assertIn("Extraction: 3 PDFs in all", text)
        self.assertRegex(text, r"Damaged files\s+1\s+33 %")
        self.assertEqual(totals.percent(1, 300), "<1 %")
        self.assertEqual(totals.percent(0, 0), "")


@unittest.skipUnless(has_screen(), "the window needs a screen")
class WindowTests(Folder):
    def setUp(self):
        super().setUp()
        import tkinter as tk
        self.tk_root = tk.Tk()
        self.tk_root.attributes("-alpha", 0.0)
        self.addCleanup(self.tk_root.destroy)

    def settle(self, window, seconds=10):
        until = time.time() + seconds
        while (window._busy or not window.sections) and time.time() < until:
            self.tk_root.update()
            time.sleep(0.02)
        self.tk_root.update()

    def test_the_window_shows_one_card_per_section_and_copies(self):
        from unittest import mock
        from mme.extraction.gui import totals as window_of
        source = lambda: ("local", lambda: totals.local_sections(self.pdfs, self.out))  # noqa: E731
        window = window_of.open_totals(self.tk_root, "1 · Local extraction", source)
        window.attributes("-alpha", 0.0)
        self.settle(window)
        cards = [child.section for child in window.area.inner.winfo_children() if hasattr(child, "section")]
        self.assertEqual([card.title for card in cards], ["Extraction", "Values in the database"])
        window.copy()
        self.assertIn("Damaged files", self.tk_root.clipboard_get())
        with mock.patch("tkinter.messagebox.showinfo"):  # asked again: the open one comes back
            self.assertIs(window_of.open_totals(self.tk_root, "1 · Local extraction", source), window)
        window.destroy()

    def test_a_job_long_to_count_is_not_counted_without_end(self):
        from mme.extraction.gui.totals import TotalsWindow
        counted = []

        def count():
            counted.append(1)
            time.sleep(0.5)  # a large job
            return totals.local_sections(self.pdfs, self.out)
        window = TotalsWindow(self.tk_root, "1 · Local extraction", lambda: ("local", count), live=False)
        window.attributes("-alpha", 0.0)
        self.settle(window)
        window._tick()  # by itself, five seconds later: too soon
        self.settle(window)
        self.assertEqual(len(counted), 1)
        window.refresh(asked=True)  # asked by the person: at once
        self.settle(window)
        self.assertEqual(len(counted), 2)
        window._pace = type(window._pace)()  # later
        window._tick()
        self.settle(window)
        self.assertEqual(len(counted), 3)
        window.destroy()

    def test_the_button_sits_in_the_window_of_the_part(self):
        from mme.extraction.gui.app import App
        from mme.extraction.gui.totals import BUTTON_TEXT
        app = App(self.tk_root, self.pdfs, self.out)
        texts = []

        def walk(widget):
            for child in widget.winfo_children():
                try:
                    texts.append(child.cget("text"))
                except Exception:
                    pass
                walk(child)
        walk(self.tk_root)
        self.assertIn(BUTTON_TEXT, texts)
        name, count = app._summary()
        self.assertEqual(count()[0].total, 3)


if __name__ == "__main__":
    unittest.main()
