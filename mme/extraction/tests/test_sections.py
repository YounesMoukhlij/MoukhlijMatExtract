# mme/extraction/tests/test_sections.py
"""The title of a section, and a line of text that only begins with the same word. The lines are those of real papers."""

import unittest

from mme.extraction.parser import DocumentParser

TITLES = {  # a title alone in its block -> its section
    "Results and discussion": "Results", "3. Results and Discussions": "Results", "METHODOLOGY": "Methods", "4.Conclusion": "Conclusion",
    "IV. DISCUSSION": "Discussion", "2.1 Experimental Section": "Methods", "■ INTRODUCTION": "Introduction", "abstract": "Abstract",
    "6. Conclusions and outlook": "Conclusion", "Data Availability Statement": "Boilerplate", "Appendix A": "Supplementary",
    "References": "References", "Acknowledgements.": "Boilerplate", "A. Computational Methods": "Methods"}
TEXT = [  # (line, whether a block begins with it)
    ("results show that the conductivity of 0.42 mS/cm", False), ("Results were fitted using RelaxIS3 (Rhd Instruments).", False),
    ("Theory Comput. 13, 1989 (2017).", True), ("Method. Phys. Rev. B 1999, 59, 1758 −1775.", True), ("Methods 2 and 3 (TL with", False),
    ("References, in", False), ("background instead of the more common Shirley", False), ("abstraction", True), ("results.", False),
    ("Supporting Information).", False), ("Supplementary Fig. 17).", True), ("Experimental Ionic Conductivity (mS/cm)", True),
    ("experimental values are listed.", False), ("Conclusion.", False), ("Summary of the data is given in Table 2", True)]


class SectionTests(unittest.TestCase):
    def setUp(self):
        self.parser = DocumentParser("x.pdf")

    def test_the_titles(self):
        for line, section in TITLES.items():
            with self.subTest(line=line):
                self.assertEqual(self.parser._section_of_line(line, True)[0], section)

    def test_the_lines_of_text(self):
        for line, begins in TEXT:
            with self.subTest(line=line):
                self.assertEqual(self.parser._section_of_line(line, begins), ("", ""))

    def test_a_title_within_a_block_and_one_under_its_number(self):
        self.assertEqual(self.parser._section_of_line("Conclusions", False)[0], "Conclusion")
        blocks = self.parser._process_page_text("the last words of the methods.\n2.5\nDiscussion\nThe ions move.", 1)
        self.assertEqual([(b["section"], b["text"]) for b in blocks],
                         [("Metadata/Header", "the last words of the methods. 2.5"), ("Discussion", "The ions move.")])

    def test_the_text_on_the_line_of_a_title_is_kept(self):
        blocks = self.parser._process_page_text("Abstract: Garnets conduct at\n0.4 mS/cm.", 1)
        self.assertEqual([(b["section"], b["text"]) for b in blocks], [("Abstract", "Garnets conduct at 0.4 mS/cm.")])

    def test_a_line_that_begins_with_references_does_not_hide_the_page(self):
        self.parser._process_page_text("Results\n\nThe sample has the lattice constant of the\nReferences, in line with the\n"
                                       "earlier value: Ea is 0.31 eV.", 1)
        self.assertEqual(self.parser._reference_lines, [])
        self.assertEqual(self.parser.current_section, "Results")


if __name__ == "__main__":
    unittest.main()
