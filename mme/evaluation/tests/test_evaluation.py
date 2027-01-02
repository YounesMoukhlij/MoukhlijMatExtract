# mme/evaluation/tests/test_evaluation.py
"""mme-eval: numbers and units read as an annotator writes them, materials compared by composition, the
matching, the scores on a small database whose right answers are known, the workbook (drawn the same
way twice, never overwritten), the annotations checked, and the agreement of two annotators."""

import io
import math
import shutil
from collections import Counter
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import openpyxl
import pandas as pd

from mme.evaluation import cli, compare, score, sheet
from mme.evaluation.about import PROPERTIES


class NumbersAndUnitsTests(unittest.TestCase):
    def test_numbers_as_people_write_them(self):
        for text, expected in [("0.31", 0.31), ("0,31", 0.31), ("1.16e-3", 1.16e-3), ("1.16 × 10−3", 1.16e-3),
                               ("1.16x10^-3", 1.16e-3), ("10^-4", 1e-4), ("10−4", 1e-4), (0.5, 0.5)]:
            self.assertAlmostEqual(compare.parse_number(text), expected, msg=text)
        for text in ("", "about 0.3", "n/a", None, float("nan")):
            self.assertIsNone(compare.parse_number(text), text)

    def test_units_to_the_database_unit(self):
        cases = [("activation_energy", "310", "meV", 0.31), ("activation_energy", "29.9", "kJ/mol", 0.30989),
                 ("ionic_conductivity", "1.16", "mS cm−1", 1.16e-3), ("ionic_conductivity", "0.1", "S/m", 1e-3),
                 ("ionic_conductivity", "5", "µS/cm", 5e-6), ("diffusion_coefficient", "1e-12", "m2/s", 1e-8),
                 ("diffusion_coefficient", "3e-9", "cm² s⁻¹", 3e-9), ("activation_energy", "0.3", "", 0.3),
                 # glued, as ChemDataExtractor writes them
                 ("ionic_conductivity", "0.5", "mScm-1", 5e-4), ("ionic_conductivity", "1.6e-4", "Scm−1", 1.6e-4),
                 ("ionic_conductivity", "2", "Sm-1", 2e-2), ("activation_energy", "29.9", "kJmol-1", 0.30989)]
        for prop, value, unit, expected in cases:
            number, why = compare.to_database_unit(prop, value, unit)
            self.assertAlmostEqual(number / expected, 1.0, places=3, msg=(value, unit, why))
        number, why = compare.to_database_unit("activation_energy", "0.3", "furlong")
        self.assertIsNone(number)
        self.assertIn("furlong", why)

    def test_same_value_within_the_tolerance(self):
        self.assertTrue(compare.same_value("activation_energy", 0.310, 0.311))
        self.assertFalse(compare.same_value("activation_energy", 0.30, 0.31))
        self.assertTrue(compare.same_value("ionic_conductivity", 1.16e-3, 1.17e-3))
        self.assertFalse(compare.same_value("ionic_conductivity", 1.16e-3, 1.16e-4))  # a decade apart


class MaterialTests(unittest.TestCase):
    def test_the_same_composition_written_two_ways(self):
        self.assertTrue(compare.same_material("Li6PS5Cl", "Li12P2S10Cl2"))
        self.assertTrue(compare.same_material("Li 6 PS 5 Cl", "Li6PS5Cl"))
        self.assertTrue(compare.same_material("Li6.4La3Zr1.4Ta0.6O12", "Li6.4La3Zr1.4Ta0.6O12"))
        self.assertTrue(compare.same_material("LLZO", "llzo"))  # names: the same text

    def test_different_materials(self):
        self.assertFalse(compare.same_material("PSe", "Na3PSe4"))
        self.assertFalse(compare.same_material("Li6PS5Cl", "Li6PS5Br"))
        self.assertFalse(compare.same_material("Li7La3Zr2O12", "Li6.4La3Zr1.4Ta0.6O12"))
        self.assertFalse(compare.same_material("", "Li6PS5Cl"))


class MatchingTests(unittest.TestCase):
    def test_the_largest_matching(self):
        # a greedy choice (0 -> 0) would leave 1 alone; the largest matching pairs both
        pairs = compare.max_matching(["a", "b"], ["x", "y"], lambda l, r: (l, r) in {("a", "x"), ("a", "y"), ("b", "x")})
        self.assertEqual(len(pairs), 2)
        self.assertIn((1, 0), pairs)

    def test_agreeing_partners_are_preferred(self):
        def item(component):
            return score.Item("p", "activation_energy", "Li6PS5Cl", 0.3, component=component)
        extracted, gold = [item("bulk"), item("total")], [item("total"), item("bulk")]
        found = score.match(extracted, gold)[("p", "activation_energy")]
        self.assertTrue(all(e.component == g.component for e, g in found.record))


# ---- a small database whose right answers are known --------------------------------------------------

def _write_database(folder: Path) -> None:
    from mme.extraction.fileurls import file_url
    folder.mkdir(parents=True)
    (folder / "pdfs").mkdir()
    for n in range(1, 5):  # the PDFs are on this computer: only such papers are drawn
        (folder / "pdfs" / f"p{n}.pdf").write_bytes(b"%PDF-1.4 test")
    pd.DataFrame([{"paper_id": f"p{n}.pdf", "filename": f"p{n}.pdf", "title": f"Paper {n}", "doi": f"10.1/p{n}",
                   "publication_year": "2024", "source_url": file_url(folder / "pdfs" / f"p{n}.pdf"), "file_sha256": f"s{n}",
                   "source_service": "unpaywall"}
                  for n in range(1, 5)]).to_csv(folder / "papers.csv", index=False)
    rows = [  # paper, material, value, component
        ("p1.pdf", "Li6PS5Cl", "0.31", "bulk"),     # correct
        ("p1.pdf", "Li6PS5Cl", "2.07", "total"),    # wrong: an electron-transfer barrier
        ("p2.pdf", "PSe", "0.25", "total"),         # partly: the material is Na3PSe4
        ("p3.pdf", "Li3InCl6", "0.33", "bulk"),     # correct
    ]
    pd.DataFrame([{"paper_id": p, "title": "t", "material_formula": m, "activation_energy_eV": v,
                   "transport_component": c, "data_origin": "experimental", "extracted_from": "Text",
                   "confidence": "0.7", "sentence": "s"} for p, m, v, c in rows]).to_csv(
        folder / "activation_energy.csv", index=False)
    pd.DataFrame([{"paper_id": "p3.pdf", "title": "t", "material_formula": "Li3InCl6", "ionic_conductivity_S_cm": "0.00149",
                   "transport_component": "total", "data_origin": "experimental", "extracted_from": "Table",
                   "confidence": "0.9", "sentence": "s"}]).to_csv(folder / "ionic_conductivity.csv", index=False)


def _annotate(path: Path, out: Path, verdicts, missed=(), done=None):
    book = openpyxl.load_workbook(path)
    values, papers, missed_sheet = book["Values"], book["Papers"], book["Missed"]
    head = [c.value for c in values[1]]
    for row in values.iter_rows(min_row=2):
        key = (row[head.index("paper_id")].value, row[head.index("value")].value)
        for name, value in verdicts.get(key, {}).items():
            row[head.index(name)].value = value
    phead = [c.value for c in papers[1]]
    for row in papers.iter_rows(min_row=2):
        if done is None or row[phead.index("paper_id")].value in done:
            row[phead.index("done")].value = "yes"
    for n, record in enumerate(missed, start=2):
        for col, value in enumerate(record, start=1):
            missed_sheet.cell(row=n, column=col, value=value)
    book.save(out)


VERDICTS = {
    ("p1.pdf", 0.31): {"verdict": "correct"},
    ("p1.pdf", 2.07): {"verdict": "wrong", "error_type": "wrong ion or species"},
    ("p2.pdf", 0.25): {"verdict": "partly", "true_material": "Na3PSe4", "error_type": "wrong material"},
    ("p3.pdf", 0.33): {"verdict": "correct"},
    ("p3.pdf", 0.00149): {"verdict": "correct"},
}
# p4 has no extracted value, but reports one: missed (in mS/cm, as the paper writes it)
MISSED = [("p4.pdf", "ionic_conductivity", "Li10GeP2S12", "12", "mS/cm", "bulk", "experimental")]


class WorkbookAndScoreTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        self.db = self.base / "web_output"
        _write_database(self.db)
        self.book = self.base / "annotation.xlsx"
        sheet.make([self.db], self.book, count=10, seed=7, version="test")

    def test_the_workbook_holds_every_paper_and_value(self):
        book = openpyxl.load_workbook(self.book)
        self.assertEqual(book.sheetnames, ["Guide", "Papers", "Values", "Missed", "Properties", "About"])
        self.assertEqual(book["Papers"].max_row - 1, 4)   # p4, without values, is drawn too
        self.assertEqual(book["Values"].max_row - 1, 5)
        self.assertTrue(book["Values"].data_validations.dataValidation)  # drop-down lists

    def _with_no_formula(self):
        """The database with two values whose material has no formula, and a workbook made from it."""
        common = {"title": "t", "category": "ELECTROCHEMICAL", "data_origin": "experimental", "extracted_from": "Text",
                  "confidence": "0.6", "page": "5"}
        pd.DataFrame([{**common, "paper_id": "p4.pdf", "property_name": "Ionic_Conductivity", "raw_value": "1.3 × 10−2 S cm−1",
                       "normalized_value": "0.013 S/cm", "unit": "S/cm", "sentence": "The SPE exhibits 1.3 × 10−2 S cm−1."},
                      {**common, "paper_id": "p4.pdf", "property_name": "Ionic_Radius", "raw_value": "0.76 Å",
                       "normalized_value": "0.76 angstrom", "unit": "angstrom", "sentence": "Its radius is 0.76 Å."}]).to_csv(
            self.db / "unassigned_values.csv", index=False)  # as an older version wrote it: it names no material
        book = self.base / "no_formula.xlsx"
        sheet.make([self.db], book, count=10, seed=7, version="test")
        return book

    def test_the_values_without_a_formula_are_in_the_workbook(self):
        values = pd.read_excel(self._with_no_formula(), sheet_name="Values", dtype=str, keep_default_na=False)
        self.assertEqual(len(values), 7)
        mine = values[values["paper_id"] == "p4.pdf"]
        self.assertEqual([tuple(r) for r in mine[["property", "material", "value", "unit"]].values],
                         [("ionic_conductivity", "no formula", "0.013", "S/cm"), ("ionic_radius", "no formula", "0.76", "Å")])
        self.assertIn("SPE", mine["sentence"].iloc[0])

    def test_their_precision_is_given_apart(self):
        done = self.base / "done.xlsx"
        _annotate(self._with_no_formula(), done, {**VERDICTS, ("p4.pdf", 0.013): {"verdict": "correct"},
                                                  ("p4.pdf", 0.76): {"verdict": "wrong", "error_type": "other"}}, MISSED)
        annotation = score.read_annotation(done)
        metrics = score.evaluate(annotation)
        apart = metrics["precision_by_material"]
        self.assertEqual((apart["no formula"]["n"], apart["no formula"]["precision"]), (2, 0.5))
        self.assertEqual(apart["with a formula"]["n"], 5)
        self.assertEqual(metrics["marks"]["all"]["judged"], 7)
        self.assertIn("| no formula | 2 | 50.0 |", score.report_text(metrics, annotation, "x", {}))

    def test_papers_without_any_value_still_make_a_workbook(self):
        for name in ("activation_energy", "ionic_conductivity"):  # a database with papers but no value yet
            path = self.db / f"{name}.csv"
            pd.read_csv(path).iloc[0:0].to_csv(path, index=False)
        book = self.base / "empty.xlsx"
        sheet.make([self.db], book, count=2, seed=1, version="test")
        workbook = openpyxl.load_workbook(book)
        self.assertEqual(workbook["Papers"].max_row - 1, 2)
        self.assertEqual(workbook["Values"].max_row, 1)  # the header only: the missed values go in "Missed"

    def test_deleted_papers_are_not_drawn_and_the_link_opens_the_local_pdf(self):
        (self.db / "pdfs" / "p1.pdf").unlink()  # deleted to free the disk
        book = self.base / "local.xlsx"
        counts = sheet.make([self.db], book, count=10, seed=1, version="test")
        self.assertEqual((counts["papers"], counts["deleted"]), (3, 1))
        papers = openpyxl.load_workbook(book)["Papers"]
        ids = [papers.cell(row=r, column=2).value for r in range(2, papers.max_row + 1)]
        self.assertNotIn("p1.pdf", ids)
        values = openpyxl.load_workbook(book)["Values"]
        self.assertNotIn("p1.pdf", [values.cell(row=r, column=3).value for r in range(2, values.max_row + 1)])
        for r in range(2, papers.max_row + 1):
            link = papers.cell(row=r, column=6).hyperlink.target
            self.assertTrue(link.startswith("file:///"))
            self.assertTrue((self.db / "pdfs" / Path(link).name).is_file())

    def _getter_for(self, unavailable=()):
        self.asked = []

        def get(papers):
            self.asked.append(papers)
            lines = {}
            for paper in papers:
                path = self.base / f"again_{paper}"
                if paper in unavailable:
                    lines[paper] = {"path": "", "address": f"https://doi.org/{paper}", "why": "no open copy"}
                    continue
                path.write_bytes(b"%PDF-1.4 again")
                lines[paper] = {"path": str(path), "same_file": "yes" if paper == "p1.pdf" else "no"}
            return lines
        return lambda folder: get

    def _papers(self, book):
        return pd.read_excel(book, sheet_name="Papers", dtype=str, keep_default_na=False)

    def test_a_deleted_pdf_is_got_again_so_every_paper_can_be_drawn(self):
        for n in (1, 2):
            (self.db / "pdfs" / f"p{n}.pdf").unlink()
        before = sheet.sample_papers([sheet.read_database(self.db)], 3, 7)["paper_id"].tolist()
        book = self.base / "again.xlsx"
        counts = sheet.make([self.db], book, count=3, seed=7, version="test", getter_for=self._getter_for())
        papers = self._papers(book)
        self.assertEqual(papers["paper_id"].tolist(), before)  # the draw does not depend on the PDFs left
        self.assertEqual((counts["papers"], counts["deleted"], counts["lost"]), (3, 0, 0))
        says = dict(zip(papers["paper_id"], papers["pdf_is"]))
        for paper, said in {"p1.pdf": sheet.SAME, "p2.pdf": sheet.ANOTHER, "p3.pdf": "", "p4.pdf": ""}.items():
            self.assertEqual(says.get(paper, said), said)
        self.assertNotIn("p3.pdf", sum(self.asked, []))  # its PDF is here: not asked for
        self.assertNotIn("Not found", openpyxl.load_workbook(book).sheetnames)
        self.assertEqual(score.read_annotation(book).done, [])  # the workbook is read as before

    def test_a_pdf_that_cannot_be_had_is_replaced_at_random_and_listed(self):
        for n in range(1, 5):
            (self.db / "pdfs" / f"p{n}.pdf").unlink()
        first = sheet.sample_papers([sheet.read_database(self.db)], 2, 7)["paper_id"].tolist()
        drawn = []
        for name in ("one.xlsx", "two.xlsx"):  # the same seed: the same papers in their place
            counts = sheet.make([self.db], self.base / name, count=2, seed=7, version="test",
                                getter_for=self._getter_for(unavailable=first[:1]))
            self.assertEqual((counts["papers"], counts["lost"]), (2, 1))
            drawn.append(self._papers(self.base / name)["paper_id"].tolist())
        self.assertEqual(drawn[0], drawn[1])
        self.assertNotIn(first[0], drawn[0])
        self.assertIn(first[1], drawn[0])
        lost = pd.read_excel(self.base / "one.xlsx", sheet_name="Not found", dtype=str, keep_default_na=False)
        self.assertEqual((lost["paper_id"][0], lost["why"][0]), (first[0], "no open copy"))

    def test_nothing_to_be_had_says_so_and_writes_nothing(self):
        for pdf in (self.db / "pdfs").iterdir():
            pdf.unlink()
        book = self.base / "none_again.xlsx"
        with self.assertRaisesRegex(sheet.NoPaperToDraw, "internet connection"):
            sheet.make([self.db], book, count=2, seed=1, version="test",
                       getter_for=self._getter_for(unavailable=[f"p{n}.pdf" for n in range(1, 5)]))
        self.assertFalse(book.exists())

    def test_the_pdfs_are_found_where_the_status_file_says(self):
        """papers.csv may name a place the PDFs were moved from; the status file of the last extraction is right."""
        papers = pd.read_csv(self.db / "papers.csv", dtype=str, keep_default_na=False)
        papers["source_url"] = "file:///moved/away.pdf"
        papers.to_csv(self.db / "papers.csv", index=False)
        lines = [{"file": f"p{n}.pdf", "result": "extracted", "paper_id": f"p{n}.pdf",
                  "path": str(self.db / "pdfs" / f"p{n}.pdf")} for n in (1, 2)]
        pd.DataFrame(lines).to_csv(self.db / "extraction_status.csv", index=False)
        counts = sheet.make([self.db], self.base / "status.xlsx", count=10, seed=1, version="test")
        self.assertEqual((counts["papers"], counts["deleted"]), (2, 2))

    def test_no_pdf_left_says_so_and_writes_nothing(self):
        for pdf in (self.db / "pdfs").iterdir():
            pdf.unlink()
        book = self.base / "none.xlsx"
        with self.assertRaisesRegex(sheet.NoPaperToDraw, "PDF on this computer"):
            sheet.make([self.db], book, count=10, seed=1, version="test")
        self.assertFalse(book.exists())

    def test_a_large_database_is_quick(self):
        """Tens of thousands of papers: the status file is read once, not once per paper (it hung before)."""
        import time
        n = 20000
        pd.DataFrame([{"paper_id": f"x{i}.pdf", "filename": f"x{i}.pdf", "title": "t", "doi": "",
                       "source_url": f"file:///gone/x{i}.pdf", "source_service": "unpaywall"} for i in range(n)]
                     + [{"paper_id": "p1.pdf", "filename": "p1.pdf", "title": "t", "doi": "10.1/p1",
                         "source_url": "", "source_service": "unpaywall"}]).to_csv(self.db / "papers.csv", index=False)
        pd.DataFrame([{"file": f"x{i}.pdf", "result": "extracted", "paper_id": f"x{i}.pdf",
                       "path": f"/gone/x{i}.pdf"} for i in range(n)]
                     + [{"file": "p1.pdf", "result": "extracted", "paper_id": "p1.pdf",
                         "path": str(self.db / "pdfs" / "p1.pdf")}]).to_csv(self.db / "extraction_status.csv",
                                                                            index=False)
        start = time.monotonic()
        counts = sheet.make([self.db], self.base / "big.xlsx", count=10, seed=1, version="test")
        self.assertLess(time.monotonic() - start, 20)
        self.assertEqual((counts["papers"], counts["deleted"]), (1, n))

    def test_only_papers_with_a_legal_copy_are_drawn(self):
        papers = pd.read_csv(self.db / "papers.csv", dtype=str, keep_default_na=False)
        papers["source_service"] = ["unpaywall", "a file of this computer", "pmc", "already in the folder"][:len(papers)]
        papers.to_csv(self.db / "papers.csv", index=False)
        log = self.base / "scrape_log.csv"  # the earlier downloader: p3 came from a shadow library, then legally again
        pd.DataFrame([{"doi": papers.loc[2, "doi"] or "10.1/p3", "title": "", "result": "saved", "source": "Sci-Hub",
                       "file": "p3.pdf", "tried_at": "2026"}]).to_csv(log, index=False)
        book = self.base / "legal.xlsx"
        counts = sheet.make([self.db], book, count=10, seed=7, version="test", legal_only=True, log=log)
        rows = list(openpyxl.load_workbook(book)["Papers"].values)
        drawn = sorted(row[rows[0].index("paper_id")] for row in rows[1:])
        self.assertEqual(counts["left_out"], 2)
        self.assertEqual(len(drawn), 2)
        self.assertTrue(all(paper_id.startswith(("p1", "p3")) for paper_id in drawn), drawn)

    def test_the_papers_read_before_are_not_drawn(self):
        """Those the extraction rules were written or checked with, listed beside the workbook by file name or by DOI:
        measured on them, the extraction would look better than it is."""
        from mme.evaluation import steps
        papers = pd.read_csv(self.db / "papers.csv", dtype=str, keep_default_na=False)
        papers.loc[papers["paper_id"] == "p3.pdf", "doi"] = "10.1002/ADFM.2023"
        papers.to_csv(self.db / "papers.csv", index=False)
        listed = self.base / steps.ALREADY_READ
        listed.write_text("P1.pdf\n\n10.1002/adfm.2023\n10.9999_not_in_the_database.pdf\n", encoding="utf-16")  # as Notepad may save it
        counts = steps.make_sheet([self.db], self.base / "second.xlsx", papers=10, legal_only=False, download=False)
        book = openpyxl.load_workbook(self.base / "second.xlsx")
        rows = list(book["Papers"].values)
        self.assertEqual(sorted(row[rows[0].index("paper_id")] for row in rows[1:]), ["p2.pdf", "p4.pdf"])
        self.assertEqual((counts["papers"], counts["read_before"]), (2, 2))
        self.assertIn(("papers read before (not drawn)", "2"), [tuple(row[:2]) for row in book["About"].values])
        head, *values = book["Values"].values
        self.assertEqual({row[head.index("paper_id")] for row in values}, {"p2.pdf"})  # p4 has no value
        listed.write_text("\n".join(f"p{n}.pdf" for n in range(1, 5)), encoding="utf-8")
        with self.assertRaisesRegex(sheet.NoPaperToDraw, "all 4 are listed as read before"):
            steps.make_sheet([self.db], self.base / "third.xlsx", papers=10, legal_only=False, download=False)
        self.assertFalse((self.base / "third.xlsx").exists())

    def test_the_draw_is_the_same_for_the_same_seed(self):
        databases = [sheet.read_database(self.db)]
        first = sheet.sample_papers(databases, 2, seed=3)["paper_id"].tolist()
        self.assertEqual(first, sheet.sample_papers(databases, 2, seed=3)["paper_id"].tolist())
        self.assertEqual(len(first), 2)

    def test_the_scores_of_a_known_case(self):
        annotated = self.base / "done.xlsx"
        _annotate(self.book, annotated, VERDICTS, MISSED)
        annotation = score.read_annotation(annotated)
        self.assertEqual(annotation.warnings, [])
        metrics = score.evaluate(annotation)
        # gold: 0.31, 0.25 (Na3PSe4), 0.33, 1.49e-3, 1.2e-2 = 5; extracted: 5
        record = metrics["levels"]["record"]["all"]
        self.assertEqual((record["tp"], record["fp"], record["fn"]), (3, 2, 2))
        value = metrics["levels"]["value"]["all"]
        self.assertEqual((value["tp"], value["fp"], value["fn"]), (4, 1, 1))  # PSe: right value, wrong material
        self.assertAlmostEqual(value["precision"], 0.8)
        self.assertEqual(metrics["error_types"], {"wrong ion or species": 1, "wrong material": 1})

        out = self.base / "scores"
        paths = score.write_report(out, metrics, annotation, "test", {})
        errors = pd.read_csv(paths["errors"])
        self.assertEqual(sorted(errors["error"]), ["false positive", "false positive", "missed", "wrong material"])
        self.assertTrue(errors["title"].notna().all())
        report = paths["report"].read_text(encoding="utf-8")
        self.assertIn("## Scores from the annotator's marks", report)
        self.assertNotIn("Record level", report)  # the pairing is for a newer run or another tool only

    def test_the_scores_from_the_marks(self):
        """TP: marked correct; FP: marked partly or wrong; FN: marked partly, or missed; accuracy: correct over
        the values involved (the Jaccard index, TP / (TP + FP + FN))."""
        annotated = self.base / "done.xlsx"
        _annotate(self.book, annotated, VERDICTS, MISSED)
        annotation = score.read_annotation(annotated)
        marks = score.evaluate(annotation)["marks"]
        overall, ea, sigma = marks["all"], marks["activation_energy"], marks["ionic_conductivity"]
        # 5 judged: 0.31, 0.33 and 1.49e-3 correct, 0.25 partly (Na3PSe4), 2.07 wrong; 1 missed (p4)
        self.assertEqual((overall["papers"], overall["judged"], overall["correct"], overall["partly"], overall["wrong"],
                          overall["missed"]), (4, 5, 3, 1, 1, 1))
        self.assertEqual((overall["tp"], overall["fp"], overall["fn"]), (3, 2, 2))
        self.assertAlmostEqual(overall["precision"], 3 / 5)
        self.assertAlmostEqual(overall["recall"], 3 / 5)
        self.assertAlmostEqual(overall["f1"], 0.6)
        self.assertAlmostEqual(overall["accuracy"], 3 / 7)  # Jaccard: TP / (TP + FP + FN)
        for name in score.MARK_SCORES:
            low, high = overall["ci95"][name]
            self.assertTrue(0.0 <= low <= overall[name] <= high <= 1.0, name)
        self.assertEqual((ea["tp"], ea["fp"], ea["fn"]), (2, 2, 1))
        self.assertAlmostEqual(ea["precision"], 0.5)
        self.assertAlmostEqual(ea["recall"], 2 / 3)
        self.assertAlmostEqual(ea["accuracy"], 2 / 5)
        self.assertEqual((sigma["precision"], sigma["recall"], sigma["accuracy"]), (1.0, 0.5, 0.5))
        self.assertNotIn("electronic_conductivity", marks)  # nothing of it judged or missed
        self.assertEqual(score.evaluate(annotation, seed=7)["marks"], marks)  # the same seed, the same figures

        report = score.report_text(score.evaluate(annotation), annotation, "test", {})
        self.assertIn("| **All** | 4 | 5 | 3 | 1 | 1 | 1 | 60.0 [", report)
        self.assertNotIn("Wilson", report)
        self.assertNotIn("alibration", report)

        # A newer run: the marks judge the workbook's values, not these — paired with the reference values instead.
        newer = score.evaluate(annotation, score.extracted_from_databases(annotation, [self.db]))
        self.assertIsNone(newer["marks"])
        text = score.report_text(newer, annotation, "newer", {})
        self.assertIn("without --source", text)
        self.assertIn("Record level", text)

    def test_the_scores_field_by_field(self):
        """5 judged: 3 correct, 1 partly (only the material wrong), 1 wrong; 1 missed. 5 true values."""
        annotated = self.base / "done.xlsx"
        _annotate(self.book, annotated, VERDICTS, MISSED)
        annotation = score.read_annotation(annotated)
        metrics = score.evaluate(annotation)
        fields = metrics["marks"]["all"]["fields"]
        for name, right in (("number", 4), ("material", 3), ("component", 4), ("origin", 4), ("other", 4)):
            self.assertAlmostEqual(fields[name]["precision"], right / 5, msg=name)
            self.assertAlmostEqual(fields[name]["recall"], right / 5, msg=name)
            low, high = fields[name]["ci95"]["precision"]
            self.assertTrue(low <= fields[name]["precision"] <= high, name)
        report = score.report_text(metrics, annotation, "test", {})
        self.assertIn("| **All** | material | 60.0 [", report)

    def test_partly_with_no_true_column_is_wrong_in_the_other_fields_only(self):
        annotated = self.base / "kind.xlsx"
        _annotate(self.book, annotated, {**VERDICTS, ("p3.pdf", 0.33): {"verdict": "partly"}}, MISSED)
        fields = score.evaluate(score.read_annotation(annotated))["marks"]["all"]["fields"]
        self.assertAlmostEqual(fields["other"]["precision"], 3 / 5)
        self.assertAlmostEqual(fields["number"]["precision"], 4 / 5)

    def test_the_scores_of_a_worked_example(self):
        """The example of the Methods: 300 extracted (240 correct, 30 partly, 30 wrong) and 60 missed."""
        scores = score._from_marks(Counter(correct=240, partly=30, wrong=30, missed=60))
        self.assertEqual((scores["tp"], scores["fp"], scores["fn"]), (240, 60, 90))
        self.assertAlmostEqual(scores["precision"], 0.800)
        self.assertAlmostEqual(scores["recall"], 240 / 330)
        self.assertAlmostEqual(scores["f1"], 0.7619, places=4)
        self.assertAlmostEqual(scores["accuracy"], 240 / 390)
        self.assertAlmostEqual(scores["accuracy"], scores["f1"] / (2 - scores["f1"]))  # J = F1 / (2 − F1)

    def test_only_the_papers_marked_done_count(self):
        annotated = self.base / "half.xlsx"
        _annotate(self.book, annotated, VERDICTS, done={"p1.pdf"})
        metrics = score.evaluate(score.read_annotation(annotated))
        self.assertEqual(metrics["papers"], 1)
        self.assertEqual(metrics["extracted"], 2)

    def test_a_paper_done_with_a_value_left_unjudged_is_left_out_and_said(self):
        annotated = self.base / "gap.xlsx"
        verdicts = {k: v for k, v in VERDICTS.items() if k != ("p3.pdf", 0.33)}
        _annotate(self.book, annotated, verdicts)
        annotation = score.read_annotation(annotated)
        self.assertNotIn("p3.pdf", annotation.done)
        self.assertTrue(any("p3.pdf" in w for w in annotation.warnings))

    def test_a_mistake_in_the_annotations_says_where(self):
        annotated = self.base / "bad.xlsx"
        _annotate(self.book, annotated, {**VERDICTS, ("p1.pdf", 0.31): {"verdict": "maybe"}})
        with self.assertRaisesRegex(score.AnnotationError, "row 2.*maybe"):
            score.read_annotation(annotated)
        _annotate(self.book, annotated, VERDICTS, [("p4.pdf", "ionic_conductivity", "LGPS", "12", "furlong")])
        with self.assertRaisesRegex(score.AnnotationError, "Missed sheet, row 2.*furlong"):
            score.read_annotation(annotated)

    def test_a_newer_run_is_scored_against_the_same_reference(self):
        annotated = self.base / "done.xlsx"
        _annotate(self.book, annotated, VERDICTS, MISSED)
        annotation = score.read_annotation(annotated)
        # the new version drops the wrong 2.07 eV and gets Na3PSe4 right
        table = pd.read_csv(self.db / "activation_energy.csv", dtype=str)
        table = table[table["activation_energy_eV"] != "2.07"]
        table.loc[table["material_formula"] == "PSe", "material_formula"] = "Na3PSe4"
        table.to_csv(self.db / "activation_energy.csv", index=False)
        metrics = score.evaluate(annotation, score.extracted_from_databases(annotation, [self.db]))
        record = metrics["levels"]["record"]["all"]
        self.assertEqual((record["tp"], record["fp"], record["fn"]), (4, 0, 1))

    def test_two_annotators(self):
        first, second = self.base / "a.xlsx", self.base / "b.xlsx"
        _annotate(self.book, first, VERDICTS, MISSED)
        _annotate(self.book, second, {**VERDICTS, ("p3.pdf", 0.33): {"verdict": "wrong", "error_type": "other"}})
        result = score.agreement(score.read_annotation(first), score.read_annotation(second))
        self.assertEqual(result["rows"], 5)
        self.assertAlmostEqual(result["raw_agreement"], 0.8)
        self.assertLess(result["kappa"], 1.0)
        self.assertEqual(set(result["kappa_fields"]), set(score.FIELDS))
        self.assertLess(result["kappa_fields"]["number"], 1.0)
        self.assertEqual(score.cohen_kappa(["a", "b"], ["a", "b"]), 1.0)


class CommandTests(unittest.TestCase):
    def setUp(self):
        from mme.extraction import about
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        patch = mock.patch.object(about, "PROJECT_HOME", self.base / "home")
        patch.start()
        self.addCleanup(patch.stop)
        cwd = Path.cwd()
        self.addCleanup(lambda: __import__("os").chdir(cwd))
        self.db = self.base / "web_output"
        _write_database(self.db)

    def _run(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_an_annotated_workbook_is_never_replaced(self):
        book = self.base / "a.xlsx"
        code, out, _ = self._run("sheet", "--source", str(self.db), "--out", str(book))
        self.assertEqual(code, 0, out)
        self.assertIn("4 papers drawn", out)
        code, _, err = self._run("sheet", "--source", str(self.db), "--out", str(book))  # no terminal to ask in
        self.assertEqual(code, 1)
        self.assertIn("already there", err)
        self.assertIn("--delete-old", err)
        code, out, _ = self._run("sheet", "--source", str(self.db), "--out", str(book), "--force")
        self.assertEqual(code, 0)
        self.assertEqual(len(list(self.base.glob("a.*.xlsx"))), 1)  # the old one is kept
        code, out, _ = self._run("sheet", "--source", str(self.db), "--out", str(book), "--delete-old")
        self.assertEqual(code, 0)
        self.assertIn("old workbook was deleted", out)
        self.assertEqual(len(list(self.base.glob("a.*.xlsx"))), 1)  # no second dated copy
        self.assertTrue(book.exists())

    def test_in_a_terminal_it_asks_what_becomes_of_the_old_workbook(self):
        book = self.base / "a.xlsx"
        self._run("sheet", "--source", str(self.db), "--out", str(book))
        with mock.patch("sys.stdin.isatty", return_value=True), mock.patch("builtins.input", return_value="c"):
            code, _, err = self._run("sheet", "--source", str(self.db), "--out", str(book))
        self.assertEqual((code, list(self.base.glob("a.*.xlsx"))), (1, []))
        with mock.patch("sys.stdin.isatty", return_value=True), mock.patch("builtins.input", return_value="k"):
            code, out, _ = self._run("sheet", "--source", str(self.db), "--out", str(book))
        self.assertEqual((code, len(list(self.base.glob("a.*.xlsx")))), (0, 1))
        with mock.patch("sys.stdin.isatty", return_value=True), mock.patch("builtins.input", return_value="d"):
            code, out, _ = self._run("sheet", "--source", str(self.db), "--out", str(book))
        self.assertEqual((code, len(list(self.base.glob("a.*.xlsx")))), (0, 1))

    def test_score_end_to_end(self):
        book, done = self.base / "a.xlsx", self.base / "done.xlsx"
        self._run("sheet", "--source", str(self.db), "--out", str(book))
        code, _, err = self._run("score", "--gold", str(book), "--out", str(self.base / "s"))
        self.assertEqual(code, 1)
        self.assertIn("marked done", err)
        _annotate(book, done, VERDICTS, MISSED)
        code, out, _ = self._run("score", "--gold", str(done), "--out", str(self.base / "s"))
        self.assertEqual(code, 0)
        self.assertIn("From the marks", out)
        self.assertRegex(out, r"all\s+60\.0\s+60\.0\s+60\.0\s+42\.9")  # precision, recall, F1, accuracy
        for name in ("report.md", "metrics.json", "errors.csv"):
            self.assertTrue((self.base / "s" / name).exists(), name)

    def test_help_makes_no_folder(self):
        with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            cli.main(["sheet", "--help"])
        self.assertFalse((self.base / "home").exists())



class SeedTests(unittest.TestCase):
    def test_the_default_seed_is_the_one_of_the_protocol(self):
        import inspect
        import re
        from mme.evaluation import benchmark, steps
        from mme.evaluation.about import SEED
        protocol = Path(__file__).resolve().parents[3] / "docs" / "EVALUATION_PROTOCOL.md"
        self.assertEqual(set(re.findall(r"seed (\d+)", protocol.read_text(encoding="utf-8"))), {str(SEED)})
        for call in (steps.make_sheet, steps.score_sheet, benchmark.run, score.evaluate, score.from_marks):
            self.assertEqual(inspect.signature(call).parameters["seed"].default, SEED, call.__name__)


if __name__ == "__main__":
    unittest.main()


class OtherToolsTests(WorkbookAndScoreTests):
    """Another tool's values, scored against the same annotations and compared with MoukhlijMatExtract."""

    def _annotation(self):
        annotated = self.base / "done.xlsx"
        _annotate(self.book, annotated, VERDICTS, MISSED)
        return score.read_annotation(annotated)

    def test_a_tool_s_csv_is_scored_the_same_way(self):
        annotation = self._annotation()
        path = self.base / "other.csv"
        pd.DataFrame([
            {"paper_id": "p1.pdf", "property": "activation_energy", "material": "Li6PS5Cl", "value": "310", "unit": "meV"},
            {"paper_id": "p4.pdf", "property": "ionic conductivity", "material": "Li10GeP2S12", "value": "12", "unit": "mS/cm"},
            {"paper_id": "p9.pdf", "property": "activation_energy", "material": "X", "value": "1"},  # not annotated: ignored
        ]).to_csv(path, index=False)
        theirs = score.predictions_from_csv(path, annotation)
        self.assertEqual(len(theirs), 2)
        record = score.evaluate(annotation, theirs)["levels"]["record"]["all"]
        self.assertEqual((record["tp"], record["fp"], record["fn"]), (2, 0, 3))

    def test_a_tool_s_csv_with_a_mistake_says_where(self):
        annotation = self._annotation()
        path = self.base / "bad.csv"
        pd.DataFrame([{"paper_id": "p1.pdf", "property": "activation_energy", "value": "0.3"}]).to_csv(path, index=False)
        with self.assertRaisesRegex(score.AnnotationError, "material"):
            score.predictions_from_csv(path, annotation)

    def test_the_paired_difference(self):
        annotation = self._annotation()
        same = score.paired_difference(annotation, annotation.extracted, annotation.extracted)
        self.assertEqual(same["difference"], 0.0)
        nothing = score.paired_difference(annotation, annotation.extracted, [])
        self.assertGreater(nothing["difference"], 0)
        self.assertLess(nothing["p_value"], 0.1)  # 4 papers only: a resampling of papers without values ties
        text = score.comparison_text({"MoukhlijMatExtract": score.evaluate(annotation)}, {"none": nothing})
        self.assertIn("paired bootstrap", text)


class ReferenceTests(unittest.TestCase):
    """Recall against a curated database, on its own papers."""

    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        self.out = self.base / "output"
        self.out.mkdir()
        pd.DataFrame([{"paper_id": "a.pdf", "doi": "10.1/a"}, {"paper_id": "b.pdf", "doi": "NONE"}]).to_csv(
            self.out / "papers.csv", index=False)
        pd.DataFrame([
            {"paper_id": "a.pdf", "material_formula": "Li6PS5Cl", "ionic_conductivity_S_cm": "0.00119", "temperature": "room temperature"},
            {"paper_id": "a.pdf", "material_formula": "Li7La3Zr2O12", "ionic_conductivity_S_cm": "0.0005", "temperature": "298 K"},
            {"paper_id": "b.pdf", "material_formula": "Li3InCl6", "ionic_conductivity_S_cm": "0.0015", "temperature": "373 K"},
        ]).to_csv(self.out / "ionic_conductivity.csv", index=False)

    def test_entries_found_by_material_value_and_temperature(self):
        from mme.evaluation import reference
        curated = pd.DataFrame([
            {"reference": "X", "ref_id": 1, "doi": "10.1/a", "composition": "Li6.0P1.0S5.0Cl1.0", "conductivity_S_cm": 1.2e-3, "temperature_K": None},
            {"reference": "X", "ref_id": 2, "doi": "10.1/a", "composition": "Li7La3Zr2O12", "conductivity_S_cm": 5e-6, "temperature_K": None},
            {"reference": "X", "ref_id": 3, "doi": "10.1/a", "composition": "Li3PS4", "conductivity_S_cm": 1e-4, "temperature_K": None},
            {"reference": "X", "ref_id": 4, "doi": "10.9/z|10.1/b", "composition": "Li3InCl6", "conductivity_S_cm": 1.5e-3, "temperature_K": 373.15},
            {"reference": "X", "ref_id": 5, "doi": "10.1/unread", "composition": "Li3YCl6", "conductivity_S_cm": 5e-4, "temperature_K": None},
        ])
        result = reference.compare(curated, self.out, {"b.pdf": "10.1/b"})  # b's DOI from its sidecar
        self.assertEqual((result.papers, result.papers_read, result.entries_read), (3, 2, 4))
        self.assertEqual((result.material, result.record_loose, result.record_strict), (3, 2, 2))  # 1.19 vs 1.2: within 2 %
        found = dict(zip(result.rows.ref_id, result.rows.found))
        self.assertTrue(found[1].startswith("material and value"))
        self.assertEqual(found[2], "material, another value")  # 5e-4 against 5e-6: two decades apart
        self.assertEqual(found[3], "not found")
        self.assertEqual(found[5], "paper not read")

    def test_another_tool_on_the_same_papers(self):
        from mme.evaluation import reference
        curated = pd.DataFrame([
            {"reference": "X", "ref_id": 1, "doi": "10.1/a", "composition": "Li6PS5Cl", "conductivity_S_cm": 1.2e-3, "temperature_K": None},
            {"reference": "X", "ref_id": 2, "doi": "10.1/a", "composition": "Li3PS4", "conductivity_S_cm": 1e-4, "temperature_K": None},
        ])
        tool = self.base / "cde.csv"
        pd.DataFrame([{"paper_id": "a.pdf", "property": "ionic_conductivity", "material": "Li3PS4", "value": "0.1", "unit": "mScm-1"},
                      {"paper_id": "a.pdf", "property": "activation_energy", "material": "Li3PS4", "value": "0.3", "unit": "eV"}]
                     ).to_csv(tool, index=False)
        folder = reference.tool_output(tool, self.out, self.base / "tools" / "cde")
        result = reference.compare(curated, folder, {})
        self.assertEqual((result.entries_read, result.material, result.record_loose), (2, 1, 1))  # Li3PS4 only
        text = reference.report([reference.compare(curated, self.out, {})], {}, "t", {"cde": [result]})
        self.assertIn("| cde | X | 2 | 1 (50.0 %) | 1 (50.0 %)", text)

    def test_a_database_is_downloaded_under_the_name_of_the_program(self):
        from mme.evaluation import reference
        from mme.web.averageScrap.http import user_agent
        reply = mock.Mock(content=b"a,b\n")
        with mock.patch("requests.get", return_value=reply) as get:
            folder = reference.download("liverpool", self.base / "curated")
        self.assertEqual(get.call_args.kwargs["headers"], {"User-Agent": user_agent()})
        for name in reference.DATABASES["liverpool"]["files"]:
            self.assertEqual((folder / name).read_bytes(), b"a,b\n")

    def test_the_doi_fields_of_the_databases(self):
        from mme.evaluation.reference import _doi, dois_of
        self.assertEqual(dois_of(_doi("10.1/A|https://doi.org/10.2/b")), ["10.1/a", "10.2/b"])
        self.assertEqual(_doi("n/a"), "")



class AgainstDatabaseTests(unittest.TestCase):
    """A database of MoukhlijMatExtract against a curated one, material by material, whatever the papers."""

    setUp = ReferenceTests.setUp  # the same small database

    def curated(self):
        return pd.DataFrame([
            {"reference": "X", "ref_id": 1, "doi": "", "composition": "Li12P2S10Cl2", "conductivity_S_cm": 1.0e-3, "temperature_K": None},
            {"reference": "X", "ref_id": 2, "doi": "", "composition": "Li6PS5Cl", "conductivity_S_cm": 4.0e-3, "temperature_K": 300.0},
            {"reference": "X", "ref_id": 3, "doi": "", "composition": "Li7La3Zr2O12", "conductivity_S_cm": 5e-6, "temperature_K": None},
            {"reference": "X", "ref_id": 4, "doi": "", "composition": "Li3InCl6", "conductivity_S_cm": 1.5e-3, "temperature_K": 373.15},
            {"reference": "X", "ref_id": 5, "doi": "", "composition": "Li3YCl6", "conductivity_S_cm": 5e-4, "temperature_K": None},
        ])

    def test_each_curated_material_met_with_its_room_temperature_values(self):
        from mme.evaluation import reference
        table = reference.against(self.curated(), self.out)
        rows = {r["composition"]: r for r in table.to_dict("records")}
        # Li3InCl6 is curated at 100 °C: not a room-temperature material, left out
        self.assertEqual(sorted(rows), ["Li12P2S10Cl2", "Li3YCl6", "Li7La3Zr2O12"])
        argyrodite = rows["Li12P2S10Cl2"]  # its two entries, 1e-3 and 4e-3: their median 2.5e-3
        self.assertEqual((argyrodite["our_material"], argyrodite["our_values"]), ("Li6PS5Cl", 1))
        self.assertAlmostEqual(argyrodite["curated_S_cm"], 2.5e-3)
        self.assertAlmostEqual(argyrodite["decades"], round(math.log10(1.19e-3 / 2.5e-3), 3))
        self.assertAlmostEqual(rows["Li7La3Zr2O12"]["decades"], 2.0)
        self.assertEqual(rows["Li3YCl6"]["our_material"], "")  # not in our database
        summary = reference.against_summary(table)
        self.assertEqual((summary["curated"], summary["found"], summary["within_0.5"], summary["within_1"]), (3, 2, 1, 1))

    def test_the_command_writes_the_comparison(self):
        from mme.evaluation import reference
        base = self.base / "eval"
        with mock.patch.object(reference, "download"), mock.patch.object(reference, "load", return_value=self.curated()), \
                mock.patch("mme.evaluation.about.DEFAULT_DIR", base), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.run_reference(cli.build_parser().parse_args(
                ["reference", "--db", "obelix", "--against", str(self.out)])), 0)
        written = base / "reference" / "against_output.csv"
        self.assertTrue(written.is_file())
        self.assertIn("2 of its 3 room-temperature materials", out.getvalue())

    def test_the_command_says_what_was_found_in_the_very_papers_of_the_curated_database(self):
        from mme.evaluation import reference
        base = self.base / "eval"
        curated = self.curated().assign(doi=["10.1/a", "10.1/unread", "10.1/a", "10.1/unread", "10.1/a"])
        with mock.patch.object(reference, "download"), mock.patch.object(reference, "load", return_value=curated), \
                mock.patch("mme.evaluation.about.DEFAULT_DIR", base), redirect_stdout(io.StringIO()) as out:
            cli.run_reference(cli.build_parser().parse_args(["reference", "--db", "obelix", "--against", str(self.out)]))
        self.assertIn("| X | 1 of 2 | 3 | 2 (66.7 %) | 1 (33.3 %) | 0 (0.0 %) | 1 (33.3 %) | 1 (33.3 %) |", out.getvalue())
        rows = pd.read_csv(base / "reference" / "same_papers_output.csv")
        self.assertEqual(list(rows["found"]), ["material and value (within 0.1 decade)", "material, another value", "not found"])


class EveryPropertyTests(unittest.TestCase):
    """The workbook offers every property chosen in the extraction settings, not only the four; each value row opens
    its paper's PDF."""

    def setUp(self):
        import json
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        self.db = self.base / "web_output"
        _write_database(self.db)
        (self.db / "run_manifest.json").write_text(json.dumps({"about": "", "runs": [
            {"part": "extraction", "settings": {"properties": ["Activation_Energy", "Ionic_Conductivity",
                                                               "Ionic_Radius", "Band_Gap", "Space_Group"]}}]}))
        pd.DataFrame([
            {"paper_id": "p1.pdf", "title": "t", "material_formula": "Li6PS5Cl", "property_name": "Ionic_Radius",
             "raw_value": "0.76 Å", "normalized_value": "0.76 angstrom", "unit": "angstrom", "extracted_from": "Text",
             "page": "2", "data_origin": "experimental", "confidence": "0.8", "sentence": "r = 0.76 Å"},
            {"paper_id": "p1.pdf", "title": "t", "material_formula": "Li6PS5Cl", "property_name": "Space_Group",
             "raw_value": "F-43m", "normalized_value": "F-43m", "unit": "", "extracted_from": "Text", "page": "3",
             "data_origin": "experimental", "confidence": "0.7", "sentence": "space group F-43m"},
            {"paper_id": "p1.pdf", "title": "t", "material_formula": "Li6PS5Cl", "property_name": "Activation_Energy",
             "raw_value": "0.31 eV", "normalized_value": "0.31 eV", "unit": "eV", "extracted_from": "Text",
             "page": "1", "data_origin": "experimental", "confidence": "0.7", "sentence": "s"},  # in its own table too
        ]).to_csv(self.db / "properties.csv", index=False)
        self.book = self.base / "annotation.xlsx"
        sheet.make([self.db], self.book, count=10, seed=7, version="test")

    def test_the_properties_sheet_and_the_missed_drop_down_list_every_chosen_property(self):
        book = openpyxl.load_workbook(self.book)
        listed = [r[0] for r in book["Properties"].iter_rows(min_row=2, values_only=True) if r[0] and r[1] is not None
                  or (r[0] and r[0].islower())]
        self.assertEqual(listed[:4], list(PROPERTIES))  # the four first
        for prop in ("ionic_radius", "band_gap", "space_group"):
            self.assertIn(prop, listed)
        units = {r[0]: r[1] for r in book["Properties"].iter_rows(min_row=2, values_only=True) if r[0]}
        self.assertEqual((units["ionic_radius"], units["band_gap"]), ("Å", "eV"))
        formulas = [str(dv.formula1) for dv in book["Missed"].data_validations.dataValidation]
        self.assertIn(f"=Properties!$A$2:$A${len(listed) + 1}", formulas)

    def test_the_values_of_other_properties_are_listed_once(self):
        values = pd.read_excel(self.book, sheet_name="Values", dtype=str)
        mine = values[values["paper_id"] == "p1.pdf"]
        self.assertEqual(sorted(mine["property"]), ["activation_energy", "activation_energy", "ionic_radius",
                                                    "space_group"])  # the activation energy not twice more
        radius = mine[mine["property"] == "ionic_radius"].iloc[0]
        self.assertEqual((float(radius["value"]), radius["unit"]), (0.76, "Å"))

    def test_every_value_row_opens_its_paper(self):
        book = openpyxl.load_workbook(self.book)
        values = book["Values"]
        head = [c.value for c in values[1]]
        self.assertIn("pdf", head)
        for r in range(2, values.max_row + 1):
            cell = values.cell(row=r, column=head.index("pdf") + 1)
            paper = values.cell(row=r, column=head.index("paper_id") + 1).value
            self.assertEqual(cell.value, "open the PDF")
            self.assertEqual(Path(cell.hyperlink.target).name, paper)

    def test_a_missed_value_of_another_property_is_scored(self):
        verdicts = {("p1.pdf", 0.76): {"verdict": "correct"}, ("p1.pdf", "F-43m"): {"verdict": "correct"}}
        missed = [("p1.pdf", "ionic_radius", "Li6PS5Cl", "0.092", "nm"),  # 0.92 Å, as the paper writes it
                  ("p2.pdf", "band_gap", "Na3PSe4", "2.1", ""),          # no unit: the database's (eV)
                  ("p2.pdf", "space_group", "Na3PSe4", "I-43m", "")]
        done = self.base / "done.xlsx"
        _annotate(self.book, done, {**VERDICTS, **verdicts}, missed, done={"p1.pdf", "p2.pdf"})
        annotation = score.read_annotation(done)
        missed_items = {g.prop: g.value for g in annotation.gold if g.kind == "missed"}
        self.assertAlmostEqual(missed_items["ionic_radius"], 0.92)
        self.assertEqual((missed_items["band_gap"], missed_items["space_group"]), (2.1, "I-43m"))
        marks = score.evaluate(annotation)["marks"]
        self.assertEqual((marks["ionic_radius"]["correct"], marks["ionic_radius"]["missed"]), (1, 1))
        self.assertEqual(marks["space_group"]["correct"], 1)
        self.assertEqual(marks["band_gap"]["missed"], 1)

    def test_a_property_not_offered_is_refused_with_the_list(self):
        done = self.base / "done.xlsx"
        _annotate(self.book, done, VERDICTS, [("p4.pdf", "melting_point", "X", "900", "K")], done={"p4.pdf"})
        with self.assertRaisesRegex(score.AnnotationError, "melting_point.*ionic_radius"):
            score.read_annotation(done)

    def test_a_workbook_made_before_the_properties_sheet_is_still_scored(self):
        book = openpyxl.load_workbook(self.book)
        del book["Properties"]
        old = self.base / "old.xlsx"
        book.save(old)
        _annotate(old, old, {**VERDICTS, ("p1.pdf", 0.76): {"verdict": "correct"},
                             ("p1.pdf", "F-43m"): {"verdict": "correct"}}, MISSED)
        self.assertEqual(score.read_annotation(old).done, ["p1.pdf", "p2.pdf", "p3.pdf", "p4.pdf"])


class PropertyNamesTests(unittest.TestCase):
    def test_names_units_and_conversion(self):
        from mme.evaluation import properties as props
        self.assertEqual(props.key("Ionic_Radius"), "ionic_radius")
        self.assertEqual(props.key("Migration_Barrier"), "activation_energy")  # an older name: the present one
        self.assertEqual(props.unit_of("lattice_parameter_a"), "Å")
        self.assertEqual(props.to_database_unit("lattice_parameter_a", "1.2", "nm"), (12.0, ""))
        self.assertEqual(props.to_database_unit("bulk_modulus", "30000", "MPa"), (30.0, ""))
        number, why = props.to_database_unit("bulk_modulus", "30", "furlongs")
        self.assertIsNone(number)
        self.assertIn("GPa", why)
        self.assertEqual(props.order(["band_gap", "ionic_radius", "activation_energy"])[0], "activation_energy")
