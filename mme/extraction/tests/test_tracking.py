# mme/extraction/tests/test_tracking.py
"""The Tracking window and what it reads: every PDF read (extraction_log.csv), what came of each one, the runs; the
cards, the search and the period; deleting the PDFs whose values are in the database and the damaged ones — never a
file that was not read. Offline: the PDFs are made here."""

import csv
import io
import os
import shutil
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from unittest import mock

from mme.extraction import filestatus, outputs
from mme.extraction.pipeline import NaLiXPipeline
from mme.extraction.tests.test_append import make_pdf
from mme.extraction.tests.test_filestatus import make_text_pdf
from mme.extraction.tests.test_gui import has_screen
from mme.extraction.tracking import EXTRACTION, EXTRACTIONS, RUNS, TIMELINE, local_source


class Folder(unittest.TestCase):
    """Three PDFs read: one with values, one with none, one damaged."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.pdfs, self.out = os.path.join(self.root, "papers"), os.path.join(self.root, "out")
        os.makedirs(self.pdfs)
        make_pdf(os.path.join(self.pdfs, "good.pdf"), "Lithium argyrodite conduction")
        make_text_pdf(os.path.join(self.pdfs, "empty.pdf"), "A history of the battery\n\nHow the first cells were built.")
        with open(os.path.join(self.pdfs, "broken.pdf"), "w", encoding="utf-8") as f:
            f.write("<html>An error page</html>")
        self.extract()
        # Deleted for good in the tests, never moved to the Trash of the computer running them.
        trash = mock.patch.multiple(outputs, send2trash=None, TO_TRASH=False)
        trash.start()
        self.addCleanup(trash.stop)

    def extract(self):
        with redirect_stdout(io.StringIO()), self.assertLogs(level="INFO"):
            NaLiXPipeline(self.pdfs, self.out).execute(max_workers=1)


class TrackedTests(Folder):
    def test_every_pdf_read_is_in_the_history_and_the_timeline(self):
        history = filestatus.read_log(self.out)
        self.assertEqual(sorted((row["file"], row["result"]) for row in history),
                         [("broken.pdf", "damaged"), ("empty.pdf", "no data"), ("good.pdf", "extracted")])
        self.assertEqual(len({row["run"] for row in history}), 1)
        snapshot = local_source(self.pdfs, self.out).read()
        self.assertIsNone(snapshot.downloads)  # a local folder downloads nothing
        self.assertEqual({e.stage for e in snapshot.events}, {EXTRACTION})
        self.assertEqual(len(snapshot.events), 3)
        self.assertEqual([e.time for e in snapshot.events], sorted((e.time for e in snapshot.events), reverse=True))
        good = next(e for e in snapshot.events if e.key == "good.pdf")
        self.assertNotEqual(good.article, "good.pdf")  # its title, from the database
        self.assertEqual(len(snapshot.extractions), 3)
        (run,) = snapshot.runs
        self.assertEqual((run["part"], run["status"]), ("Extraction", "finished"))
        self.assertIn("papers added 2", run["summary"])
        # A second run reads only the damaged PDF again (it is tried by every run until it is replaced or deleted).
        self.extract()
        again = filestatus.read_log(self.out)[3:]
        self.assertEqual([(row["file"], row["result"]) for row in again], [("broken.pdf", "damaged")])

    def test_the_cards_count_and_filter_the_lines(self):
        from mme.extraction.gui.tracking import groups, lines, since
        tabs = lines(local_source(self.pdfs, self.out).read())
        cards = {g.label: sum(1 for line in tabs[EXTRACTIONS] if g.keep(line)) for g in groups(EXTRACTIONS, False)}
        self.assertEqual((cards["All"], cards["Extracted"], cards["No data"], cards["Damaged"]), (3, 1, 1, 1))
        self.assertNotIn("Downloaded", [g.label for g in groups(TIMELINE, False)])  # nothing downloads here
        self.assertIn("Downloaded", [g.label for g in groups(TIMELINE, True)])
        self.assertEqual({line.file for line in tabs[EXTRACTIONS] if line.deletable},
                         {"good.pdf", "empty.pdf", "broken.pdf"})
        self.assertEqual(since(0, datetime(2026, 12, 4, 15, 30)), "2026-12-04 00:00:00")
        self.assertEqual(since(7, datetime(2026, 12, 4, 15, 30)), "2026-11-27 00:00:00")
        self.assertEqual(since(None), "")


class DeletingTests(Folder):
    def test_only_the_pdfs_read_in_full_and_unchanged_can_be_deleted(self):
        self.assertEqual(sorted(item["file"] for item in filestatus.deletable(self.out, self.pdfs)),
                         ["empty.pdf", "good.pdf"])
        make_pdf(os.path.join(self.pdfs, "good.pdf"), "Another paper under the same name", formula="Na3PS4")
        self.assertEqual([item["file"] for item in filestatus.deletable(self.out, self.pdfs)], ["empty.pdf"])

    def test_a_copy_of_a_paper_of_the_database_can_be_deleted_too(self):
        """A copy is read once, as the paper it is a copy of: it goes even when that paper's PDF went before it."""
        shutil.copy(os.path.join(self.pdfs, "good.pdf"), os.path.join(self.pdfs, "same.pdf"))
        self.sidecar("same")
        self.extract()
        self.assertEqual({row["file"]: row["result"] for row in filestatus.read(self.out)}["same.pdf"], filestatus.COPY)
        filestatus.delete_extracted(self.out, self.pdfs, files=["good.pdf"])
        self.assertEqual(sorted(item["file"] for item in filestatus.deletable(self.out, self.pdfs)),
                         ["empty.pdf", "same.pdf"])
        result = filestatus.delete_extracted(self.out, self.pdfs)
        self.assertEqual((result["deleted"], result["records"]), (2, 1))
        self.assertEqual(os.listdir(self.pdfs), ["broken.pdf"])
        # Another file put under the copy's name since is not a copy: it stays.
        make_pdf(os.path.join(self.pdfs, "same.pdf"), "Another paper", formula="Na3PS4")
        self.assertEqual(filestatus.deletable(self.out, self.pdfs), [])

    def test_a_pdf_under_the_name_of_a_paper_read_from_another_file(self):
        """The database read this paper from another file; the one here is, byte for byte, another of its papers."""
        shutil.copy(os.path.join(self.pdfs, "empty.pdf"), os.path.join(self.pdfs, "good.pdf"))
        self.assertEqual(sorted(item["file"] for item in filestatus.deletable(self.out, self.pdfs)),
                         ["empty.pdf", "good.pdf"])

    def test_deleting_keeps_the_data_and_the_damaged_pdf(self):
        result = filestatus.delete_extracted(self.out, self.pdfs)
        self.assertEqual((result["deleted"], result["failed"], result["to_trash"]), (2, [], False))
        self.assertGreater(result["bytes"], 0)
        self.assertEqual(sorted(os.listdir(self.pdfs)), ["broken.pdf"])
        lines = {row["file"]: row for row in filestatus.read(self.out)}
        self.assertEqual((lines["good.pdf"]["result"], lines["good.pdf"]["pdf_in_folder"]), ("extracted", "no"))
        self.assertEqual(lines["broken.pdf"]["pdf_in_folder"], "yes")
        with open(os.path.join(self.out, "papers.csv"), encoding="utf-8-sig") as f:
            self.assertEqual(len(list(csv.DictReader(f))), 2)  # the values stay
        self.extract()  # the next run reads nothing again: the deleted PDFs are not new
        self.assertEqual(len([r for r in filestatus.read_log(self.out) if r["result"] != "damaged"]), 2)

    def sidecar(self, stem, data=None):
        import json
        with open(os.path.join(self.pdfs, f"{stem}.json"), "w", encoding="utf-8") as f:
            json.dump({"doi": "10.1/x", "source_service": "openalex", "sha256": "0" * 64} if data is None else data, f)

    def test_each_pdf_takes_its_download_record_along(self):
        self.sidecar("good")
        self.sidecar("broken")  # damaged: its PDF stays, so does its record
        result = filestatus.delete_extracted(self.out, self.pdfs)
        self.assertEqual((result["deleted"], result["records"], result["failed"]), (2, 1, []))
        self.assertEqual(sorted(os.listdir(self.pdfs)), ["broken.json", "broken.pdf"])

    def test_a_json_of_your_own_is_never_taken_for_a_record(self):
        self.sidecar("good", {"notes": "mine"})
        result = filestatus.delete_extracted(self.out, self.pdfs)
        self.assertEqual(result["records"], 0)
        self.assertIn("good.json", os.listdir(self.pdfs))

    def test_the_records_left_by_pdfs_deleted_earlier_go_too(self):
        os.remove(os.path.join(self.pdfs, "good.pdf"))  # deleted before deleting took the record along
        self.sidecar("good")
        self.sidecar("broken")
        self.assertEqual([item["file"] for item in filestatus.leftover_sidecars(self.out, self.pdfs)], ["good.json"])
        result = filestatus.delete_extracted(self.out, self.pdfs)
        self.assertEqual((result["deleted"], result["records"]), (1, 1))  # empty.pdf, and good.json
        self.assertEqual(sorted(os.listdir(self.pdfs)), ["broken.json", "broken.pdf"])

    def test_the_question_says_what_goes_and_what_stays(self):
        from mme.extraction.gui.delete_pdfs import question
        chosen = filestatus.deletable(self.out, self.pdfs)
        text = question(chosen, to_trash=True, web=True)
        for words in ("Delete 2 extracted PDF(s)", "good.pdf", "values stay in the database", "Trash",
                      "not get them again", "Failed and not yet extracted PDFs are kept"):
            self.assertIn(words, text)
        self.assertNotIn("damaged", text)
        broken = filestatus.damaged(self.out, self.pdfs)
        self.assertIn("1 damaged PDF(s) go too (broken.pdf)", question(chosen, to_trash=True, web=True, damaged=broken))
        alone = question([], to_trash=True, web=False, damaged=broken)
        self.assertIn("Delete 1 damaged PDF(s)", alone)
        self.assertIn("put a good copy in the folder", alone)

    def web_extraction(self):
        with redirect_stdout(io.StringIO()), self.assertLogs(level="INFO") as said:
            NaLiXPipeline(self.pdfs, self.out, origin="web").execute(max_workers=1)
        return "\n".join(said.output)

    def test_a_damaged_pdf_the_web_part_downloaded_is_deleted_by_the_extraction(self):
        import hashlib
        with open(os.path.join(self.pdfs, "broken.pdf"), "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        self.sidecar("broken", {"source_service": "wayback", "sha256": sha})
        self.extract()  # a local extraction deletes nothing by itself
        self.assertIn("broken.pdf", os.listdir(self.pdfs))
        said = self.web_extraction()
        self.assertEqual(sorted(os.listdir(self.pdfs)), ["empty.pdf", "good.pdf"])
        self.assertIn("1 damaged PDF(s) of the web part deleted (broken.pdf)", said)
        line = {row["file"]: row for row in filestatus.read(self.out)}["broken.pdf"]
        self.assertEqual((line["result"], line["pdf_in_folder"]), (filestatus.DAMAGED, "no"))

    def test_a_damaged_pdf_of_your_own_is_only_deleted_when_asked(self):
        self.web_extraction()  # no record beside it: not downloaded by the program
        self.assertIn("broken.pdf", os.listdir(self.pdfs))
        self.sidecar("broken")  # the record of another file: yours took its place
        self.web_extraction()
        self.assertIn("broken.pdf", os.listdir(self.pdfs))
        self.assertEqual([item["file"] for item in filestatus.damaged(self.out, self.pdfs)], ["broken.pdf"])

    def test_a_good_copy_put_in_place_of_a_damaged_pdf_is_never_deleted_as_damaged(self):
        make_pdf(os.path.join(self.pdfs, "broken.pdf"), "The good copy", formula="Na3PS4")
        os.utime(os.path.join(self.pdfs, "broken.pdf"), (1_000_000_000, 1_000_000_000))  # an old date says nothing
        self.assertEqual(filestatus.damaged(self.out, self.pdfs), [])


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
        while (window._busy or not window.tabs) and time.time() < until:
            self.tk_root.update()
            time.sleep(0.02)
        self.tk_root.update()

    def open(self):
        from mme.extraction.gui import tracking
        window = tracking.open_tracking(self.tk_root, "1 · Local extraction", lambda: local_source(self.pdfs, self.out))
        window.attributes("-alpha", 0.0)
        self.settle(window)
        return window

    def test_the_window_shows_filters_exports_and_deletes(self):
        from mme.extraction.gui import tracking
        window = self.open()
        tabs = [window.book.tab(t, "text") for t in window.book.tabs()]
        self.assertEqual(tabs, [TIMELINE, EXTRACTIONS, RUNS])  # no Downloads tab for a local folder
        self.assertEqual(len(window.tables[TIMELINE].tree.get_children()), 3)
        self.assertIn("3 of 3 line(s) shown", window.status.get())
        window.book.select(window.pages[EXTRACTIONS])
        self.tk_root.update()
        labels = [g.label for g in tracking.groups(EXTRACTIONS, False)]
        window.choose(EXTRACTIONS, labels.index("Damaged"))
        shown = window.tables[EXTRACTIONS].tree.get_children()
        self.assertEqual([window.line(EXTRACTIONS, iid).file for iid in shown], ["broken.pdf"])
        window.choose(EXTRACTIONS, labels.index("Damaged"))  # the same card again: every line
        self.assertEqual(len(window.tables[EXTRACTIONS].tree.get_children()), 3)
        window.search.set("empty")
        self.assertEqual(len(window.tables[EXTRACTIONS].tree.get_children()), 1)
        window.search.set("")
        target = os.path.join(self.root, "view.csv")
        with mock.patch("tkinter.filedialog.asksaveasfilename", return_value=target):
            window.export()
        with open(target, encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[0][:2], ["result", "article / file"])
        self.assertEqual(sorted(row[0] for row in rows[1:]), ["damaged", "extracted", "no data"])
        # Deleting the extracted PDFs: asked, done, said; the window reads the records again.
        told = []
        from mme.extraction.gui import delete_pdfs
        delete_pdfs.offer_deletion(window, self.out, self.pdfs, confirm=lambda *a, **k: True,
                                   tell=lambda *a, **k: told.append(a[1]), on_done=lambda r: window.refresh(force=True))
        until = time.time() + 10
        while len(told) < 1 and time.time() < until:
            self.tk_root.update()
            time.sleep(0.02)
        self.assertIn("3 PDF(s) deleted", told[0])  # the damaged one too
        self.settle(window)
        window.choose(EXTRACTIONS, labels.index("PDF deleted"))
        self.assertEqual(len(window.tables[EXTRACTIONS].tree.get_children()), 3)
        with mock.patch("tkinter.messagebox.showinfo"):
            self.assertIs(tracking.open_tracking(self.tk_root, "1 · Local extraction",
                                                 lambda: local_source(self.pdfs, self.out)), window)
        window.destroy()

    def test_a_new_record_shows_by_itself_while_live(self):
        window = self.open()
        self.assertEqual(len(window.tables[TIMELINE].tree.get_children()), 3)
        make_pdf(os.path.join(self.pdfs, "second.pdf"), "Sodium conductors", formula="Na3PS4", doi="10.1234/two.2024")
        self.extract()
        window.refresh()  # what the live tick does: the records changed, so they are read again
        self.settle(window)
        self.assertEqual(len(window.tables[TIMELINE].tree.get_children()), 5)  # the new PDF, and the damaged read again
        newest = window.tables[TIMELINE].tree.get_children()[0]
        self.assertIn("fresh", window.tables[TIMELINE].tree.item(newest, "tags"))  # what just happened, in bold
        window.destroy()

    def test_the_button_sits_in_the_window_of_the_part(self):
        from mme.extraction.gui.app import App
        from mme.extraction.gui.tracking import BUTTON_TEXT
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
        self.assertEqual(app._tracking().input_dir, os.path.abspath(self.pdfs))


if __name__ == "__main__":
    unittest.main()
