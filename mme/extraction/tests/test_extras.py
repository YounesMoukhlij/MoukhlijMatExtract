# mme/extraction/tests/test_extras.py
"""What pip cannot bring: downloaded by the program itself, once, checked, and never half there (extras.py)."""

import contextlib
import hashlib
import io
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import requests

from mme.extraction import extras, extractor, runcontrol
from mme.extraction.models import NoLanguageModel


def _wheel() -> bytes:
    """A language model as its site gives it, in small."""
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w") as wheel:
        wheel.writestr("en_core_web_sm/__init__.py", "")
        wheel.writestr(f"en_core_web_sm/{extras.MODEL}/config.cfg", "[nlp]")
        wheel.writestr(f"en_core_web_sm/{extras.MODEL}/parser/model", "weights")
    return made.getvalue()


class _Answer:
    """What requests.get gives: the bytes, or an error on the way."""

    def __init__(self, data: bytes = b"", status: int = 200):
        self.data, self.status_code = data, status

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code), response=self)

    def iter_content(self, size):
        for start in range(0, len(self.data), 7):
            yield self.data[start:start + 7]


class ExtrasTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp()) / "extras"
        self.addCleanup(shutil.rmtree, self.folder.parent, True)
        self.wheel, self.data = _wheel(), b"english " * 20
        for name, value in (("FOLDER", self.folder),
                            ("LANGUAGE_MODEL", extras.LANGUAGE_MODEL._replace(sha256=hashlib.sha256(self.wheel).hexdigest())),
                            ("OCR_DATA", extras.OCR_DATA._replace(sha256=hashlib.sha256(self.data).hexdigest()))):
            patch = mock.patch.object(extras, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        slept = mock.patch.object(runcontrol, "sleep")
        slept.start()
        self.addCleanup(slept.stop)

    @contextlib.contextmanager
    def _site(self, *answers):
        with mock.patch.object(requests, "get", side_effect=list(answers)) as asked:
            yield asked

    def _left(self):
        return sorted(p.name for p in self.folder.iterdir()) if self.folder.is_dir() else []

    def test_it_is_downloaded_once_and_kept(self):
        self.assertIsNone(extras.language_model())
        self.assertIsNone(extras.ocr_data())
        with self._site(_Answer(self.wheel), _Answer(self.data)) as asked:
            model, ocr = extras.fetch_language_model(), extras.fetch_ocr_data()
            self.assertEqual((extras.fetch_language_model(), extras.fetch_ocr_data()), (model, ocr))
        self.assertEqual(asked.call_count, 2)
        self.assertEqual((extras.language_model(), extras.ocr_data()), (model, ocr))
        self.assertEqual((model / "parser" / "model").read_text(), "weights")
        self.assertFalse((model / "__init__.py").exists())  # the model alone, not the package around it
        self.assertEqual((ocr / "eng.traineddata").read_bytes(), self.data)
        self.assertEqual(self._left(), [extras.MODEL, "tessdata"])

    def test_a_file_cut_short_is_asked_again_and_never_used(self):
        with self._site(_Answer(self.wheel[:50]), _Answer(status=503), _Answer(self.wheel)):
            self.assertTrue((extras.fetch_language_model() / "config.cfg").is_file())
        with self._site(*[_Answer(b"a login page")] * 3), self.assertRaisesRegex(extras.NotFetched, "not the right one"):
            extras.fetch_ocr_data()
        self.assertEqual(self._left(), [extras.MODEL])

    def test_without_internet_it_says_what_to_do(self):
        with self._site(requests.ConnectionError("no route")) as asked, \
                self.assertRaises(extras.NotFetched) as said:
            extras.fetch_language_model()
        self.assertEqual(asked.call_count, 1)  # not three times: nothing changes in two seconds
        for needed in ("The English language model", "Connect to the internet", extras.LANGUAGE_MODEL.url, str(self.folder)):
            self.assertIn(needed, str(said.exception))

    def test_the_file_put_there_by_hand_is_used(self):
        self.folder.mkdir(parents=True)
        (self.folder / extras.LANGUAGE_MODEL.file).write_bytes(self.wheel)
        (self.folder / extras.OCR_DATA.file).write_bytes(self.data[:-1])  # not whole
        with self._site(requests.ConnectionError("offline")) as asked:
            self.assertTrue(extras.fetch_language_model().is_dir())
            with self.assertLogs(level="WARNING") as said, self.assertRaises(extras.NotFetched):
                extras.fetch_ocr_data()
        self.assertEqual(asked.call_count, 1)
        self.assertIn("is not used", said.output[0])

    def test_a_damaged_one_is_replaced(self):
        with self._site(_Answer(self.wheel), _Answer(self.wheel)):
            model = extras.fetch_language_model()
            (model / "parser" / "model").unlink()
            extras.fetch_language_model(again=True)
        self.assertEqual((model / "parser" / "model").read_text(), "weights")
        self.assertEqual(self._left(), [extras.MODEL])

    def test_stop_ends_the_download(self):
        with self._site(_Answer(self.wheel)), mock.patch.object(runcontrol, "check", side_effect=runcontrol.StepStopped), \
                self.assertRaises(runcontrol.StepStopped):
            extras.fetch_language_model()
        self.assertEqual(self._left(), [])

    @unittest.skipIf(os.name == "nt" or not hasattr(os, "geteuid") or os.geteuid() == 0, "permissions are not refused here")
    def test_a_folder_that_cannot_be_written_is_said(self):
        self.folder.mkdir(parents=True)
        self.folder.chmod(0o500)
        self.addCleanup(self.folder.chmod, 0o700)
        with self._site(_Answer(self.wheel)), self.assertRaisesRegex(extras.NotFetched, "could not be written in"):
            extras.fetch_language_model()


class LanguageModelTests(unittest.TestCase):
    """The extraction takes the model the program downloaded, and none starts without one."""

    def setUp(self):
        before = (extractor.nlp, extractor.NLP_MODEL, extractor._HAS_PARSER)
        self.addCleanup(lambda: (setattr(extractor, "nlp", before[0]), setattr(extractor, "NLP_MODEL", before[1]),
                                 setattr(extractor, "_HAS_PARSER", before[2])))
        self.here = before[0]
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        patch = mock.patch.object(extras, "FOLDER", folder)
        patch.start()
        self.addCleanup(patch.stop)

    def _as_on_a_new_computer(self, downloaded):
        """spaCy finds no installed model, and loads the downloaded one once it is there."""
        def load(model, **_):
            if model == downloaded and downloaded.is_dir():
                return self.here
            raise OSError("[E050] Can't find model")
        return mock.patch.object(extractor.spacy, "load", side_effect=load)

    def test_the_first_extraction_downloads_it(self):
        if extractor.NLP_MODEL.startswith("no language model"):
            self.skipTest("no language model on this computer")
        name = extractor.NLP_MODEL
        target = extras.FOLDER / extras.MODEL

        def fetch(again):
            target.mkdir(parents=True)
            (target / "config.cfg").touch()
        with self._as_on_a_new_computer(target):
            extractor._load_language_model()
            self.assertIn("no language model", extractor.NLP_MODEL)
            self.assertFalse(extractor._HAS_PARSER)
            with mock.patch.object(extras, "fetch_language_model", side_effect=fetch) as fetched:
                extractor.require_language_model()
                extractor.require_language_model()  # there now: not asked again
        self.assertEqual(fetched.call_count, 1)
        self.assertEqual(extractor.NLP_MODEL, name)
        self.assertTrue(extractor._HAS_PARSER)

    def test_none_starts_without_it(self):
        with self._as_on_a_new_computer(extras.FOLDER / extras.MODEL):
            extractor._load_language_model()
            with mock.patch.object(extras, "fetch_language_model", side_effect=extras.NotFetched("no answer from github.com")), \
                    self.assertRaisesRegex(NoLanguageModel, "No extraction without it: no answer"):
                extractor.require_language_model()
            with mock.patch.object(extras, "fetch_language_model"), self.assertRaisesRegex(NoLanguageModel, "cannot be loaded"):
                extractor.require_language_model()


if __name__ == "__main__":
    unittest.main()
