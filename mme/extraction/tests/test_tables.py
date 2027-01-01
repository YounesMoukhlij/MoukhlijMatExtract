# mme/extraction/tests/test_tables.py
"""Tables printed without ruling lines (mme/extraction/tables.py), and how their columns are read."""

import unittest

from mme.extraction.chemistry import ChemistryEngine
from mme.extraction.extractor import ExtractorEngine
from mme.extraction.parser import _MATERIAL_HEADER
from mme.extraction.tables import caption_tables


class _Page:
    """A pdfplumber page as caption_tables reads it: its width and its words."""

    def __init__(self, lines, width=600.0):
        self.width, self._words = width, []
        for top, cells in lines:  # (top, [(x0, text), …]): one line of words
            for x0, text in cells:
                self._words.append({"x0": x0, "x1": x0 + 5.5 * len(text), "top": top, "bottom": top + 9, "text": text})

    def extract_words(self, **_):
        return list(self._words)


def _table(lines, width=600.0):
    found = caption_tables(_Page(lines, width))
    return found[0] if found else None


def _prose(text, x=50.0, space=3.0):
    """A line of running text: its words one space (3 points, more in a justified line) apart."""
    cells = []
    for word in text.split():
        cells.append((x, word))
        x += 5.5 * len(word) + space
    return cells


# One column of running text, a caption, a two-line header, three rows, then running text again.
PAGE = [
    (40, _prose("The conductivity was measured by impedance spectroscopy between 25 and 100 °C.")),
    (60, _prose("Table 2. Ionic conductivity of the samples.")),
    (80, [(50, "Sample"), (200, "σ"), (330, "Ea")]),
    (92, [(200, "(S"), (213, "cm−1)"), (330, "(eV)")]),
    (110, [(50, "Li6PS5Cl"), (200, "1.2"), (219, "×"), (227, "10−3"), (330, "0.31")]),
    (124, [(50, "Li6PS5Br"), (200, "8.0"), (219, "×"), (227, "10−4"), (330, "0.35")]),
    (138, [(50, "Li6PS5I"), (200, "2.1"), (219, "×"), (227, "10−6"), (330, "0.45")]),
    (170, _prose("These values agree well with those reported before for argyrodite electrolytes.")),
]


class UnruledTableTests(unittest.TestCase):
    def test_a_table_under_its_caption(self):
        number, rows = _table(PAGE)
        self.assertEqual(number, "2")
        self.assertEqual(rows[0], ["Sample", "σ (S cm−1)", "Ea (eV)"])  # the two header lines, one cell per column
        self.assertEqual(rows[1:], [["Li6PS5Cl", "1.2 × 10−3", "0.31"], ["Li6PS5Br", "8.0 × 10−4", "0.35"],
                                    ["Li6PS5I", "2.1 × 10−6", "0.45"]])  # the running text after it is left out

    def test_a_name_wider_than_its_column_and_the_title_of_the_next_section(self):
        """Table 3 of 10.3390/ma15124079: "−log σ (S·cm−1)" starts before its column and a section title follows the last
        row. The first two columns were read as one, "0.03 2.66", and the title as a row, "3.4" S/cm."""
        page = [(60, _prose("Table 3. Oxygen ion conductivity values of the ceramics.")),
                (80, [(213, "x"), (260, "−log"), (284, "σ"), (292, "(S·cm−1)"), (383, "Ea"), (396, "(eV)"), (420, "±"), (428, "0.01")]),
                (96, [(207, "0.00"), (305, "2.72"), (404, "1.11")]),
                (107, [(207, "0.03"), (305, "2.66"), (404, "0.82")]),
                (118, [(207, "0.10"), (305, "3.42"), (404, "1.08")]),
                (140, _prose("3.4. Chemical Stability in the Melt", x=166.0)),
                (156, _prose("The chemical stability of oxide materials is an important parameter to evaluate for devices."))]
        self.assertEqual(_table(page)[1], [["x", "−log σ (S·cm−1)", "Ea (eV) ± 0.01"], ["0.00", "2.72", "1.11"],
                                           ["0.03", "2.66", "0.82"], ["0.10", "3.42", "1.08"]])

    def test_rows_that_begin_with_a_number_are_no_section_title(self):
        page = [(60, _prose("Table 1. Samples.")), (80, [(50, "No."), (120, "Sample"), (330, "Ea"), (344, "(eV)")]),
                (96, [(50, "1."), (120, "Li6PS5Cl"), (330, "0.31")]), (110, [(50, "2."), (120, "Li6PS5Br"), (330, "0.35")])]
        self.assertEqual(_table(page)[1][1:], [["1.", "Li6PS5Cl", "0.31"], ["2.", "Li6PS5Br", "0.35"]])

    def test_a_line_of_text_below_does_not_split_the_columns(self):
        page = [*PAGE[1:-1], (152, _prose("at x = 0 to 95.6% at x = 0.20 (Fig. S4 in the ESM) [44].", space=6.0))]
        self.assertEqual(_table(page)[1][:2], [["Sample", "σ (S cm−1)", "Ea (eV)"], ["Li6PS5Cl", "1.2 × 10−3", "0.31"]])

    def test_no_caption_no_table(self):
        self.assertIsNone(_table([line for line in PAGE if line[0] != 60]))

    def test_a_ruled_table_already_read_is_not_read_again(self):
        self.assertEqual(caption_tables(_Page(PAGE), skip=[(40, 75, 500, 150)]), [])


class HeaderTests(unittest.TestCase):
    def test_the_unit_in_square_brackets_or_after_a_slash(self):
        for header, cell, value in (("σ Li+ [S cm−1]", "4.03 × 10−9", "4.03e-09 S/cm"), ("E a [eV]", "0.70", "0.7 eV"),
                                    ("σ / S cm−1", "1.2 × 10−3", "0.0012 S/cm"), ("Ea / eV", "0.31", "0.31 eV"),
                                    ("Ea (GB) (eV)", "0.4", "0.4 eV")):
            cat, prop = ExtractorEngine._match_header_property(header)
            field = ExtractorEngine._extract_cell_value(cell, header, cat, prop, "1", "Results", {"caption": "x"})
            self.assertEqual(field.normalized_value, value, header)

    def test_a_quantity_is_taken_only_in_the_unit_of_its_column(self):
        """A cell of a transport quantity goes to a column of one unit (S/cm, eV): its own unit read whole, else the
        header's — and a cell in another unit is left out, never written as S/cm or eV."""
        cases = (("12 mS cm −1", "Ionic Conductivity", "Ionic_Conductivity", "0.012 S/cm"),  # was 12 S/cm
                 ("8.92 × 10 −4 S cm −1 (RT)/-", "σ", "Ionic_Conductivity", "0.000892 S/cm"),
                 ("0.02 at 30 °C", "Ionic conductivity (S/cm)", "Ionic_Conductivity", "0.02 S/cm"),
                 ("3.5", "σ (mS cm−1)", "Ionic_Conductivity", "0.0035 S/cm"),
                 ("35 kJ/mol", "Ea", "Activation_Energy", "0.3627 eV"),
                 ("25", "σ (MPa)", "Ionic_Conductivity", None),        # a flexural strength, once 25 S/cm
                 ("281", "Ea (Wh/kg)", "Activation_Energy", None),     # an energy density, once 281 eV
                 ("96 %", "σ", "Ionic_Conductivity", None))
        for cell, header, prop, value in cases:
            field = ExtractorEngine._extract_cell_value(cell, header, "ELECTROCHEMICAL", prop, "1", "Results",
                                                        {"caption": "x"})
            self.assertEqual(field and field.normalized_value, value, cell)

    @staticmethod
    def _read(header, cell):
        found = ExtractorEngine._match_header_property(header)
        field = found and ExtractorEngine._extract_cell_value(cell, header, *found, "1", "Results", {"caption": "x"})
        return field.normalized_value if field else None

    def test_the_logarithm_of_a_conductivity(self):
        for header, cell, value in (("−log σ (S·cm−1)", "2.66", "0.00219 S/cm"), ("log σ (S/cm)", "−3.5", "0.000316 S/cm"),
                                    ("log10(σ / S cm−1)", "-4.2", "6.31e-05 S/cm"), ("ln σ (S/cm)", "−8.1", "0.000304 S/cm"),
                                    ("log σ (mS cm−1)", "0.5", "0.00316 S/cm"), ("log σ (S/cm)", "1.2 × 10−4", "0.00012 S/cm"),
                                    # No conductivity, or not said which: left out, never written as S/cm.
                                    ("log(σT) (S K/cm)", "-1.2", None), ("Conductivity (log scale) (S/cm)", "1.9", None),
                                    ("log σ (S/cm)", "3.5", None), ("log σ (S/cm)", "500", None)):
            self.assertEqual(self._read(header, cell), value, f"{header}: {cell}")

    def test_the_power_of_ten_of_a_column(self):
        for header in ("σtotal (×10−4 S cm−1)", "σ (10-4 S/cm)", "σ × 10−4 (S cm−1)", "σ (S cm−1) × 10−4", "σ x 10−4 S/cm",
                       "σ [10 −4 S cm −1]", "σ /10−4 S cm−1", "σ total (S cm-1 x 10-4)", "σg(×10−4Scm−1)", "σ ×104 (S/cm)",
                       "Ionic conductivity [×10−4 S cm−1, @70 °C]"):
            self.assertEqual(self._read(header, "4.96"), "0.000496 S/cm", header)
        for header, cell, value in (("Diffusivity, 10−9 m2/s", "4.96", "4.96e-05 cm**2/s"), ("σ (S cm−1, 25 °C)", "1.2e-5", "1.2e-05 S/cm"),
                                    ("σ (×10−4 S/cm)", "1.2 × 10−4", "0.00012 S/cm"),  # a power of its own: the cell's
                                    # A value in the header, a range, a frequency: no factor of the column.
                                    ("σ (S/cm) 1.07 × 10 −3", "0.02", "0.02 S/cm"), ("σ (S·cm–1) 10–5–10–3", "0.02", "0.02 S/cm"),
                                    ("σ (S cm−1) at 10−3 Hz", "0.02", "0.02 S/cm"), ("σ (10^4 S/cm)", "3", None)):
            self.assertEqual(self._read(header, cell), value, f"{header}: {cell}")

    def test_a_power_of_ten_whose_signs_the_pdf_does_not_name(self):
        for header, cell, value in (("σ total (S/ cm)", "1.2 × 10 (cid:0) 6", "1.2e-06 S/cm"), ("σ (S/cm)", "2.51 (cid:3) 10 –4", "0.000251 S/cm"),
                                    ("Ionic Conductivity (cid:0) (S cm 1)", "1.6 × 10 (cid:0) 6", "1.6e-06 S/cm"),
                                    # Cut in two by the lines of the table: neither half is the value.
                                    ("σ (S/cm)", "5.98 × 10", None), ("σ (S/cm)", "1.28 ×", None), ("σ (S/cm)", "10 (cid:0) 6", None)):
            self.assertEqual(self._read(header, cell), value, f"{header}: {cell}")

    def test_two_numbers_in_one_cell_give_no_value(self):
        for header, cell, value in (("Relative density [%] Activation energy (eV)", "84 0.34", None), ("σ (S/cm)", "0.03 2.66", None),
                                    ("σ (S/cm)", "3 1.13 17", None), ("Ea (eV)", "0.34 [12]", "0.34 eV"),
                                    ("Ea (eV)", "0.34 ± 0.02", "0.34 eV"), ("σ (S cm−1)", "5.6 10-8", "5.6e-08 S/cm"),
                                    ("σ (mS cm−1)", "1.2 (25 °C)", "0.0012 S/cm")):
            self.assertEqual(self._read(header, cell), value, f"{header}: {cell}")

    def test_a_subscript_put_after_the_unit(self):
        self.assertEqual(ExtractorEngine._match_header_property("E (eV) a"), ("ELECTROCHEMICAL", "Activation_Energy"))

    def test_the_prefactor_of_an_arrhenius_law_is_not_a_conductivity(self):
        for header in ("σ 0 (S/cm)", "σ0 (S cm−1)", "σ ∞ (S/m)", "Pre-exponential factor σ (S/cm)"):
            self.assertIsNone(ExtractorEngine._match_header_property(header), header)
        for header in ("σ (S/cm)", "σ RT (S/cm)", "σ 0 at 220 °C", "Conductivity at 303K σ 0 (S cm−1)"):
            self.assertEqual(ExtractorEngine._match_header_property(header),
                             ("ELECTROCHEMICAL", "Ionic_Conductivity"), header)

    def test_the_column_of_the_materials(self):
        for header in ("Samples", "Sample name", "Nominal composition", "Chemical formula", "Electrolytes", "Compound"):
            self.assertTrue(_MATERIAL_HEADER.match(header), header)
        for header in ("x (pfu)", "Ea (eV)", "Synthesis", "Systematic error"):
            self.assertFalse(_MATERIAL_HEADER.match(header), header)


def _block(headers, *rows):
    return {"type": "Table", "headers": headers, "rows": [dict(zip(headers, row)) for row in rows], "caption": "Table 1",
            "material_column": "NONE", "text": "Table 1", "page": 1, "section": "Results", "ref_number": "1"}


class HeaderOnSeveralLinesTests(unittest.TestCase):
    TABLE = _block(["Sample", "Bulk", "Bulk_2"], ["", "σ RT", "E a"], ["", "(S cm−1)", "(eV)"], ["", "±30%", ""],
                   ["Li6PS5Cl", "1.2 × 10−3", "0.31"], ["Li6PS5Br", "8.0 × 10−4", "0.35"])

    def test_the_lines_are_joined(self):
        whole = ExtractorEngine._with_whole_header(self.TABLE)
        self.assertEqual(whole["headers"], ["Sample", "Bulk σ RT (S cm−1)", "Bulk E a (eV)"])
        self.assertEqual(whole["material_column"], "Sample")
        self.assertEqual([row["Sample"] for row in whole["rows"]], ["Li6PS5Cl", "Li6PS5Br"])

    def test_the_values_are_read_and_the_stored_table_stays_as_printed(self):
        found = ExtractorEngine.extract_all([self.TABLE])
        self.assertEqual([(f.material_formula, f.normalized_value) for f in found["ELECTROCHEMICAL"]["Ionic_Conductivity"]],
                         [("Li6PS5Cl", "0.0012 S/cm"), ("Li6PS5Br", "0.0008 S/cm")])
        self.assertEqual(found["tables"][0].headers, self.TABLE["headers"])

    def test_any_other_table_stays_as_it_is(self):
        for table in (_block(["Sample", "σ (S cm−1)"], ["", "at RT"], ["Li6PS5Cl", "1.2 × 10−3"]),  # already read
                      _block(["Sample", "Cell"], ["", "a (Å)"], ["Li6PS5Cl", "9.86"]),               # no transport
                      _block(["Sample", "Bulk"], ["", "σ (S cm−1)"], ["", "none"]),                  # no number at all
                      _block(["Sample", "Bulk"], ["", "σ 0 (S cm−1)"], ["Li6PS5Cl", "3.3"]),         # a pre-factor
                      _block(["Sample", "Bulk"], ["", "σ (S cm−1) 8.0 7.9 1.0"], ["Li6PS5Cl", "3.3"])):
            self.assertIs(ExtractorEngine._with_whole_header(table), table)


class HydrideTests(unittest.TestCase):
    def test_the_count_of_a_last_hydrogen_is_kept(self):
        # hydrogen is −1 in BH4 and +1 in NH2: no simple rule balances Li3(BH4)(NH2)2, and its 8 is no citation
        self.assertEqual([m["formula"] for m in ChemistryEngine.find_materials("Li3BN2H8 and Li4BN3H10")],
                         ["Li3BH8N2", "Li4BH10N3"])


if __name__ == "__main__":
    unittest.main()


def _materials_of(sentence):
    found = ExtractorEngine.extract_all([{"text": sentence, "type": "Text", "page": 1, "section": "Results"}])
    return [(f.material_formula, f.normalized_value) for prop in ("Ionic_Conductivity", "Activation_Energy",
            "Electronic_Conductivity", "Diffusion_Coefficient") for f in found["ELECTROCHEMICAL"][prop]]


class RoleTests(unittest.TestCase):
    """A material named in a role that is never the measured sample takes no value."""

    def test_the_electrode_of_a_battery(self):
        self.assertEqual(_materials_of("The F-GPE shows an ionic conductivity of 2.24 × 10−4 S cm−1, and the NCA//Li "
                                       "battery keeps 178 mAh g−1."), [("NONE", "0.000224 S/cm")])
        self.assertEqual(_materials_of("The PEO/LiTFSI electrolyte reached 2.7 mS cm−1 at 60 °C in a LiFePO4 full cell."),
                         [("NONE", "0.0027 S/cm")])

    def test_a_reagent_and_a_group_of_a_name(self):
        self.assertEqual(_materials_of("This work with NaH2PO4 as a new phosphate source reached an ionic conductivity "
                                       "of 1.98 × 10−4 S cm−1."), [("NONE", "0.000198 S/cm")])
        self.assertEqual(_materials_of("A PIL matrix with TpPa-SO3Li COF as fillers reached a conductivity of "
                                       "1.32 × 10−3 S cm−1."), [("NONE", "0.00132 S/cm")])

    def test_what_stays_the_materials_own(self):
        self.assertEqual(_materials_of("Li6PS5Cl reached 1.1 × 10−3 S cm−1, and the Li6PS5Cl/LiCoO2 cell delivered "
                                       "120 mAh g−1."), [("Li6PS5Cl", "0.0011 S/cm")])
        self.assertEqual(_materials_of("Cathode materials such as LiCoO2 with high electronic conductivity (10−3 S cm−1) "
                                       "need no carbon."), [("LiCoO2", "0.001 S/cm")])


def _table_block(caption, headers, rows):
    return {"type": "Table", "page": 2, "section": "Results", "table_number": "2", "caption": caption,
            "headers": headers, "material_column": "Samples" if "Samples" in headers else "NONE", "rows": rows,
            "text": " ".join(headers) + " " + " ".join(" ".join(r.values()) for r in rows)}


class TableRowMaterialTests(unittest.TestCase):
    def test_rows_of_a_series_whose_formula_is_unknown_are_not_given_one(self):
        block = _table_block("Table 2. Conductivities of LATP-xSn (x = 0–0.4).", ["x", "σt (mS/cm)"],
                             [{"x": "0", "σt (mS/cm)": "0.0505"}, {"x": "0.1", "σt (mS/cm)": "0.0633"}])
        found = ExtractorEngine.extract_all([block])
        self.assertEqual({f.material_formula for f in found["ELECTROCHEMICAL"]["Ionic_Conductivity"]}, {"NONE"})

    def test_the_rows_of_a_table_of_fillers(self):
        block = _table_block("Table 4. Influence of inorganic fillers on ionic conductivity.", ["Samples", "σ (S cm−1)"],
                             [{"Samples": "Al2O3", "σ (S cm−1)": "1.25 × 10−4"}, {"Samples": "SiO2", "σ (S cm−1)": "4.4 × 10−5"}])
        found = ExtractorEngine.extract_all([block])
        self.assertEqual({f.material_formula for f in found["ELECTROCHEMICAL"]["Ionic_Conductivity"]}, {"NONE"})

    def test_a_formula_a_cell_spaces_out(self):
        block = _table_block("Table 1. Perovskites.", ["Samples", "σ total (mS/cm)"],
                             [{"Samples": "(Li 0.375 Sr 0.4375 )(Ta0.75Zr0.25 )O 3-δ", "σ total (mS/cm)": "0.094"},
                              {"Samples": "(Li0.34La0.51 )TiO 3-δ", "σ total (mS/cm)": "0.02"}])
        found = ExtractorEngine.extract_all([block])
        self.assertEqual(sorted(f.material_formula for f in found["ELECTROCHEMICAL"]["Ionic_Conductivity"]),
                         ["Li0.34La0.51TiO3-δ", "Sr0.4375Li0.375Zr0.25Ta0.75O3-δ"])
