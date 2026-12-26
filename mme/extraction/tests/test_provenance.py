# mme/extraction/tests/test_provenance.py
"""Reproducibility: the run manifest and the extracted_with column say how a result was made; the data dictionary
describes every column the program writes, and docs/DATA_DICTIONARY.md is current."""

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from mme.extraction import provenance, schema


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, True)

    def test_each_run_is_appended_with_its_settings_environment_and_files(self):
        (self.folder / "a.csv").write_text("x\n1\n2\n", encoding="utf-8")
        (self.folder / "previous_20260101").mkdir()
        (self.folder / "previous_20260101" / "old.csv").write_text("x\n", encoding="utf-8")
        provenance.Run("test", self.folder, settings={"k": 1}).finish({"n": 2})
        provenance.Run("test", self.folder, settings={"k": 2}).finish({"n": 3}, status="stopped")
        runs = json.loads((self.folder / provenance.MANIFEST).read_text(encoding="utf-8"))["runs"]
        self.assertEqual([r["settings"]["k"] for r in runs], [1, 2])
        self.assertEqual(runs[1]["status"], "stopped")
        first = runs[0]
        self.assertEqual(first["outputs"]["a.csv"]["rows"], 2)
        self.assertEqual(first["outputs"]["a.csv"]["sha256"],
                         hashlib.sha256((self.folder / "a.csv").read_bytes()).hexdigest())
        self.assertNotIn("previous_20260101/old.csv", first["outputs"])  # earlier databases are not outputs
        self.assertIn("pandas", first["environment"]["packages"])
        self.assertIn("python", first["environment"])

    def test_an_unreadable_manifest_is_kept_aside_not_lost(self):
        (self.folder / provenance.MANIFEST).write_text("{ broken", encoding="utf-8")
        provenance.Run("test", self.folder, settings={}).finish()
        self.assertEqual(len(list(self.folder.glob(f"{provenance.MANIFEST}.unreadable-*"))), 1)
        self.assertEqual(len(json.loads((self.folder / provenance.MANIFEST).read_text())["runs"]), 1)

    def test_each_paper_says_what_read_it(self):
        text = provenance.extracted_with()
        self.assertIn("MoukhlijMatExtract", text)
        self.assertRegex(text, r"en_core_\w+ \d|no language model")


from mme.extraction.tests.docs_here import needs_docs  # noqa: E402  (docs/ is kept out of git)


class DictionaryTests(unittest.TestCase):
    def test_every_column_is_described(self):
        self.assertEqual(schema.missing(), [])
        for row in schema.rows():
            self.assertTrue(row["description"].strip(), row)

    @needs_docs
    def test_the_published_dictionary_is_current(self):
        doc = schema.DOC
        self.assertTrue(doc.exists(), "docs/DATA_DICTIONARY.md is missing: make dictionary")
        self.assertEqual(doc.read_text(encoding="utf-8"), schema.markdown(),
                         "docs/DATA_DICTIONARY.md is out of date: make dictionary")


class CommandLineTests(unittest.TestCase):
    def test_the_command_is_written_so_that_it_can_be_typed_again(self):
        from unittest import mock
        from mme.extraction.provenance import command_line
        for started, said in (("/x/mme/ranking/__main__.py", "python -m mme.ranking --top 5"),
                              ("/home/mme/site-packages/mme/web/__main__.py", "python -m mme.web --top 5"),
                              ("/x/bin/mme-rank", "mme-rank --top 5")):
            with mock.patch("sys.argv", [started, "--top", "5"]):
                self.assertEqual(command_line(), said)


if __name__ == "__main__":
    unittest.main()
