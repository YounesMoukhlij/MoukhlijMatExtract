"""What a paper states and what is assumed stand in two columns, and are read back from both forms of a table."""
import csv
import tempfile
import unittest
from pathlib import Path

from LocalExtraction.conditions import condition, shown, split
from LocalExtraction.exporter import COLUMNS, StrictExporter

OLD = {"temperature": "room temperature", "pressure": "0.3 GPa",
       "basis": "structure: stated | temperature: assumed (no temperature) | pressure: stated"}
NEW = {"temperature": "NONE", "assumed_temperature": "room temperature", "pressure": "0.3 GPa",
       "assumed_pressure": "NONE", "basis": OLD["basis"]}


class Conditions(unittest.TestCase):
    def test_both_forms_say_the_same(self):
        for row in (OLD, NEW, {**OLD, "assumed_temperature": "not recorded (written by an earlier version)"}):
            self.assertEqual(condition(row), ("room temperature", True))
            self.assertEqual(condition(row, "pressure"), ("0.3 GPa", False))
            self.assertEqual(shown(row), "room temperature (assumed)")
            self.assertEqual(shown(row, "pressure"), "0.3 GPa")
        self.assertEqual(condition({}), ("", False))
        self.assertEqual(condition({"temperature": "NONE", "assumed_temperature": "NONE"}), ("", False))

    def test_a_checked_temperature_wins_over_the_assumed_one(self):
        self.assertEqual(condition({**NEW, "temperature": "298.0 K", "basis": "temperature: stated (checked by hand)"}),
                         ("298.0 K", False))

    def test_the_basis_of_another_condition_is_not_taken(self):
        self.assertEqual(split("300.0 K", "pressure: assumed (none) | temperature: stated", "temperature"), ("300.0 K", "NONE"))
        self.assertEqual(split("ambient pressure", "pressure: assumed (none)", "pressure"), ("NONE", "ambient pressure"))

    def test_an_earlier_database_is_brought_up_to_date(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, columns in COLUMNS.items():
                kept = [c for c in columns if not c.startswith("assumed_")]
                with open(Path(folder) / f"{name}.csv", "w", encoding="utf-8-sig", newline="") as f:
                    writer = csv.DictWriter(f, fieldnames=kept, restval="x")
                    writer.writeheader()
                    if "temperature" in kept:
                        writer.writerow({"paper_id": "A.pdf", **OLD})
            self.assertTrue(StrictExporter.can_upgrade(folder))
            StrictExporter.upgrade(folder)
            self.assertEqual(StrictExporter.lacking(folder), {})
            for name in ("ionic_conductivity", "properties"):
                with open(Path(folder) / f"{name}.csv", encoding="utf-8-sig", newline="") as f:
                    row = next(csv.DictReader(f))
                self.assertEqual({k: row[k] for k in NEW}, NEW)


if __name__ == "__main__":
    unittest.main()
