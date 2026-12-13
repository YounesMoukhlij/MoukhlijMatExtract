# LocalExtraction/tests/docs_here.py
"""Whether the documents (docs/: the manual, the command reference, the data dictionary, …) are here to be checked.

docs/ is kept out of git (.gitignore): a checkout on GitHub, or a fresh clone, has none. The tests that read the
documents are then skipped with that reason — never failed; on the computer that has docs/, they run in full. The
program itself does without them (mme_home.shipped gives no document to copy)."""

import unittest

import mme_home

DOCS_FOLDER = mme_home.folder(mme_home.DOCS)
HERE = (DOCS_FOLDER / "MANUAL.md").is_file()
WHY = f"docs/ is kept out of git (.gitignore): there is no {DOCS_FOLDER} to check here"

needs_docs = unittest.skipUnless(HERE, WHY)
