# mme/extraction/tests/test_fulltext.py
"""Reading a paper from its publisher's XML: what the XML states is kept, and a paper is read from it once."""

import csv
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mme.extraction import fulltext
from mme.extraction.jats import ArticleParser, NotAnArticle, _title, holds_full_text
from mme.extraction.pipeline import NaLiXPipeline

FILLER = "The powders were ground, pressed and sintered in air before every measurement. " * 40
VALUE = "The ionic conductivity of Li7La3Zr2O12 is 3.1 × 10<sup>-4</sup> S cm<sup>-1</sup> at 25 °C"


def article(body="", doi="10.1000/abc", title="Garnet electrolytes for solid batteries"):
    return f"""<?xml version="1.0"?><article><front><article-meta><article-id pub-id-type="doi">{doi}</article-id>
<title-group><article-title>{title}</article-title></title-group><pub-date><year>2021</year></pub-date></article-meta></front>
<body><sec><title>Results</title><p>{VALUE}.</p><p>{FILLER}</p>{body}</sec></body></article>"""


def make_pdf(path, pages):
    from mme.extraction.pdflib import pymupdf
    with pymupdf.open() as document:
        for text in pages:
            document.new_page().insert_textbox((50, 50, 550, 800), text, fontsize=9)
        document.save(str(path))


class Reading(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def blocks(self, body):
        path = self.dir / "a.xml"
        path.write_text(article(body), encoding="utf-8")
        return ArticleParser(str(path)).parse()[1]

    def text(self, body):
        return " ".join(b["text"] for b in self.blocks(body))

    def test_powers_and_citations_are_told_apart(self):
        text = self.text('<p>It is 2.0 × 10<sup>-3</sup> S/cm.<sup><xref ref-type="bibr" rid="b">12</xref></sup> '
                         'Next.<sup>[<xref ref-type="bibr" rid="c"><sup>39</sup></xref>]</sup></p>')
        self.assertRegex(text, r"10\^?[−-]3")
        self.assertIn("[12]", text)
        self.assertIn("[39]", text)
        self.assertNotIn("[ [", text)

    def test_merged_cells_are_repeated(self):
        table = ('<table-wrap><label>Table 2</label><caption><p>Conductivities</p></caption><table><thead><tr>'
                 '<th>Phase</th><th>Material</th><th>σ (S/cm)</th></tr></thead><tbody><tr><td rowspan="2">cubic</td>'
                 '<td>Li7La3Zr2O12</td><td>3e-4</td></tr><tr><td>Li6PS5Cl</td><td>1e-3</td></tr></tbody></table></table-wrap>')
        block = next(b for b in self.blocks(table) if b["type"] == "Table")
        self.assertEqual(block["table_number"], "2")
        self.assertEqual(block["text"].count("cubic"), 2)

    def test_the_formulas_of_a_table_are_read_whole(self):
        from mme.extraction.chemistry import ChemistryEngine
        table = ('<table-wrap><label>Table 1</label><caption><p>Conductivities</p></caption><table><thead><tr><th>Material</th>'
                 '<th>σ (S/cm)</th></tr></thead><tbody>'
                 '<tr><td>Li<sub>2.5</sub>Zr<sub>0.5</sub>In<sub>0.5</sub>Cl<sub>6</sub></td><td>1.4e-3</td></tr>'
                 '<tr><td>Li<sub>2+</sub><italic><sub>x</sub></italic>Zr<sub>1\u2010</sub><italic><sub>x</sub></italic>In<italic>'
                 '<sub>x</sub></italic>Cl<sub>6</sub></td><td>1.0e-3</td></tr>'
                 '<tr><td>Na<sub>3</sub>Zr<sub>3\u2013</sub><italic><sub>x</sub></italic>Si<sub>2</sub>P<italic><sub>x</sub></italic>'
                 'O<sub>11.5+</sub><italic><sub>x</sub></italic><sub>/2</sub></td><td>5e-3</td></tr></tbody></table></table-wrap>')
        text = next(b for b in self.blocks(table) if b["type"] == "Table")["text"]
        self.assertEqual([m["formula"] for m in ChemistryEngine.find_materials(text)],
                         ["Li2.5Zr0.5In0.5Cl6", "Li2+xZr1-xInxCl6", "Na3Zr3-xSi2PxO11.5+x/2"])

    def test_a_quantity_under_a_group_title_is_still_found(self):
        self.assertEqual(_title(["Electrochemical properties", "Ea (eV)"]), "Ea (eV) Electrochemical properties")
        self.assertEqual(_title(["Bulk", "σ / S cm−1"]), "σ (S cm−1) Bulk")
        self.assertEqual(_title(["σ", "S/cm"]), "σ S/cm")

    def test_without_its_text_it_is_no_article(self):
        for data in (b"", b"<html/>", b"<article><body><p>short</p></body></article>", article().encode()[:900]):
            self.assertFalse(holds_full_text(data))
        self.assertTrue(holds_full_text(article().encode()))
        path = self.dir / "b.xml"
        path.write_text("<article><body><p>short</p></body></article>")
        with self.assertRaises(NotAnArticle):
            ArticleParser(str(path)).parse()

    def test_the_page_comes_from_the_pdf(self):
        make_pdf(self.dir / "a.pdf", ["An introduction about batteries and their many uses today.",
                                      "Another page: the sample was heated slowly under flowing argon gas overnight."])
        blocks = [{"type": "Text", "text": "The sample was heated slowly under flowing argon gas overnight.", "page": "NONE"}]
        fulltext.place(blocks, str(self.dir / "a.pdf"))
        self.assertEqual(blocks[0]["page"], 2)


class Extraction(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.papers, self.out = Path(folder.name, "papers"), Path(folder.name, "out")
        self.papers.mkdir()
        checked = mock.patch("mme.extraction.about.PROJECT_HOME", Path(folder.name))
        checked.start()
        self.addCleanup(checked.stop)

    def run_it(self):
        return NaLiXPipeline(str(self.papers), str(self.out)).execute(max_workers=1)

    def rows(self, table="papers"):
        with open(self.out / f"{table}.csv", encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    def pdf(self):
        make_pdf(self.papers / "a.pdf", ["Garnet electrolytes for solid batteries\nhttps://doi.org/10.1000/abc\n" + FILLER[:900],
                                         "The ionic conductivity of Li7La3Zr2O12 is 3.1 × 10-4 S cm-1 at 25 °C. " + FILLER[:900]])

    def test_an_xml_that_came_later_is_read_once_and_replaces_the_paper(self):
        self.pdf()
        self.assertEqual(self.run_it(), 1)
        (before,) = self.rows()
        (self.papers / "a.xml").write_text(article(), encoding="utf-8")
        self.run_it()
        (after,) = self.rows()
        self.assertEqual(after["paper_id"], before["paper_id"])
        self.assertIn(fulltext.READ, after["extracted_with"])
        self.assertEqual({r["page"] for r in self.rows("ionic_conductivity")}, {"2"})
        self.assertEqual(self.run_it(), 0)

    def test_the_xml_alone_is_enough(self):
        (self.papers / "a.xml").write_text(article(), encoding="utf-8")
        self.assertEqual(self.run_it(), 1)
        (paper,) = self.rows()
        self.assertEqual((paper["paper_id"], paper["doi"]), ("a.pdf", "10.1000/abc"))
        (value,) = self.rows("ionic_conductivity")
        self.assertAlmostEqual(float(value["ionic_conductivity_S_cm"]), 3.1e-4)
        with open(self.out / "extraction_status.csv", encoding="utf-8-sig") as f:
            self.assertNotIn("damaged", f.read().lower())
        self.assertEqual(self.run_it(), 0)

    def test_an_unusable_xml_leaves_the_pdf_and_is_not_tried_again(self):
        self.pdf()
        (self.papers / "a.xml").write_text("<article><body><p>only this</p></body></article>")
        self.assertEqual(self.run_it(), 1)
        self.assertIn(fulltext.UNUSABLE, self.rows()[0]["extracted_with"])
        self.assertEqual(self.run_it(), 0)

    def test_a_paper_checked_by_hand_is_not_read_again(self):
        from mme.extraction.verification import CORRECT, IONIC, Verifications
        self.pdf()
        self.run_it()
        Verifications.of(self.out, prop=IONIC).set(self.rows("ionic_conductivity")[0], CORRECT)
        (self.papers / "a.xml").write_text(article(), encoding="utf-8")
        self.assertEqual(fulltext.checked_by_hand(str(self.out)), {"a.pdf"})
        self.assertEqual(self.run_it(), 0)
        self.assertNotIn(fulltext.READ, self.rows()[0]["extracted_with"])

    def test_the_window_counts_the_papers_to_read_again(self):
        from mme.extraction.gui.results import pending_pdfs
        self.pdf()
        self.run_it()
        self.assertEqual(pending_pdfs(str(self.papers), str(self.out)), 0)
        (self.papers / "a.xml").write_text(article(), encoding="utf-8")
        self.assertEqual(pending_pdfs(str(self.papers), str(self.out)), 1)
        self.run_it()
        self.assertEqual(pending_pdfs(str(self.papers), str(self.out)), 0)


if __name__ == "__main__":
    unittest.main()
