# mme/home/tests/test_home.py
"""What a user's ~/MoukhlijMatExtract gets from the package: configs/ (every job file, made when missing, never written
over) and docs/ (every document, kept up to date)."""

import logging
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import mme.home
from mme.extraction.tests import docs_here
from mme.extraction.tests.docs_here import needs_docs  # docs/ is kept out of git: checked where it is


class HomeTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp()) / "MoukhlijMatExtract"
        self.addCleanup(shutil.rmtree, self.home.parent, True)

    def test_a_fresh_home_gets_every_job_file(self):
        mme.home.populate(self.home)
        configs = sorted(p.relative_to(self.home / "configs").as_posix() for p in (self.home / "configs").rglob("*.yaml"))
        self.assertEqual(configs, mme.home.shipped(mme.home.CONFIGS))
        for name in ("electrolyte/sse.yaml", "electrolyte/garnet_nasicon.yaml", "electrolyte/garnet.yaml",
                     "electrolyte/halide.yaml", "cathode/cathode.yaml", "cathode/cathode_olivine.yaml",
                     "anode/anode.yaml", "anode/anode_silicon.yaml"):
            self.assertIn(name, configs)
        self.assertEqual(sorted(p.name for p in (self.home / "configs").iterdir()), ["anode", "cathode", "electrolyte"])

    def test_the_job_files_of_an_earlier_version_move_into_the_three_folders_as_they_are(self):
        configs = self.home / "configs"
        configs.mkdir(parents=True)
        for name in ("garnet.yaml", "cathode.yaml", "my_own.yaml"):
            (configs / name).write_text(f"name: edited {name}\n", encoding="utf-8")
        mme.home.populate(self.home)
        self.assertEqual((configs / "electrolyte" / "garnet.yaml").read_text(encoding="utf-8"), "name: edited garnet.yaml\n")
        self.assertEqual((configs / "cathode" / "cathode.yaml").read_text(encoding="utf-8"), "name: edited cathode.yaml\n")
        self.assertEqual([p.name for p in configs.glob("*.yaml")], ["my_own.yaml"])  # the user's own: left where it is
        self.assertIn(str(configs / "my_own.yaml"), mme.home.job_files(configs))
        self.assertEqual(len(mme.home.job_files(configs)), len(mme.home.shipped(mme.home.CONFIGS)) + 1)
        # Already in its folder: neither copy is written over.
        (configs / "garnet.yaml").write_text("name: another\n", encoding="utf-8")
        mme.home.populate(self.home)
        self.assertEqual((configs / "garnet.yaml").read_text(encoding="utf-8"), "name: another\n")
        self.assertEqual((configs / "electrolyte" / "garnet.yaml").read_text(encoding="utf-8"), "name: edited garnet.yaml\n")

    def test_a_first_start_leaves_the_log_for_the_command_to_set_up(self):
        """Once it did not, and the first command of a new user said nothing: neither its progress nor what went wrong."""
        (self.home / "configs").mkdir(parents=True)
        (self.home / "configs" / "garnet.yaml").write_text("name: edited\n", encoding="utf-8")  # one to move, and to say
        with mock.patch.object(logging.getLogger(), "handlers", []) as handlers:
            self.assertTrue(mme.home.populate(self.home))
        self.assertEqual(handlers, [])

    @needs_docs
    def test_a_fresh_home_gets_every_document(self):
        mme.home.populate(self.home)
        docs = sorted(p.name for p in (self.home / "docs").iterdir())
        self.assertEqual(docs, mme.home.shipped(mme.home.DOCS))
        for name in ("MANUAL.md", "COMMANDS.md", "DATA_DICTIONARY.md", "LIMITATIONS.md", "EVALUATION_PROTOCOL.md"):
            self.assertIn(name, docs)

    def test_a_job_file_the_user_edited_is_never_written_over(self):
        mme.home.populate(self.home)
        job = self.home / "configs" / "electrolyte" / "garnet.yaml"
        job.write_text("name: mine\n", encoding="utf-8")
        mme.home.populate(self.home)
        self.assertEqual(job.read_text(encoding="utf-8"), "name: mine\n")

    @needs_docs
    def test_a_document_is_brought_up_to_date(self):
        mme.home.populate(self.home)
        manual = self.home / "docs" / "MANUAL.md"
        manual.write_text("an older manual", encoding="utf-8")
        written = mme.home.populate(self.home)
        self.assertNotEqual(manual.read_text(encoding="utf-8"), "an older manual")
        self.assertEqual(written, [manual])
        self.assertEqual(mme.home.populate(self.home), [])  # nothing to do the next time

    def test_without_the_documents_a_home_still_gets_its_job_files(self):
        """docs/ is kept out of git: a checkout without it fills the home with the job files, and fails on nothing."""
        real = mme.home.folder
        no_docs = self.home.parent / "no-docs"  # as a checkout from GitHub: no docs/ at all
        with mock.patch.object(mme.home, "folder", lambda kind: no_docs if kind == mme.home.DOCS else real(kind)):
            mme.home.populate(self.home)
            self.assertEqual(mme.home.status(self.home)["docs"], [])
        self.assertTrue((self.home / "configs" / "electrolyte" / "garnet_nasicon.yaml").is_file())
        self.assertFalse((self.home / "docs").exists())

    def test_every_command_fills_the_home_when_it_starts(self):
        from mme.extraction import about
        here = Path.cwd()
        self.addCleanup(lambda: __import__("os").chdir(here))
        with mock.patch.object(about, "PROJECT_HOME", self.home):
            about.enter_project_home("local")
        self.assertTrue((self.home / "configs" / "electrolyte" / "garnet_nasicon.yaml").is_file())
        if docs_here.HERE:  # docs/ is kept out of git: no document to copy without it
            self.assertTrue((self.home / "docs" / "MANUAL.md").is_file())

if __name__ == "__main__":
    unittest.main()
