# mme/app/tests/test_release.py
"""What a release needs to be consistent: one version everywhere, the licence files in every copy, and the Pythons it is
tested on."""

import re
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # the repository


class ReleaseTests(unittest.TestCase):
    def test_the_version_is_the_same_in_the_package_and_its_citation(self):
        version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
        cited = re.search(r'^version:\s*"?([^"\s]+)"?', (ROOT / "CITATION.cff").read_text(encoding="utf-8"), re.M)
        self.assertEqual(cited.group(1), version)

    def test_every_copy_carries_its_licence_its_notice_and_its_citation(self):
        """NOTICE says that every copy keeps CITATION.cff: the wheel and the source archive were built without it."""
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        self.assertEqual(set(project["license-files"]), {"LICENSE", "NOTICE", "CITATION.cff"})
        self.assertIn("include CITATION.cff", (ROOT / "MANIFEST.in").read_text(encoding="utf-8").splitlines())

    def test_the_pythons_it_installs_on_are_those_it_is_tested_on(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        lowest, first_refused = map(int, re.fullmatch(r">=3\.(\d+),<3\.(\d+)", project["requires-python"]).groups())
        listed = [int(c.rsplit(".", 1)[1]) for c in project["classifiers"] if re.search(r":: 3\.\d+$", c)]
        workflow = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
        tested = sorted({int(v) for v in re.findall(r'"3\.(\d+)"', workflow)})
        self.assertEqual(listed, list(range(lowest, first_refused)))
        self.assertEqual(tested, listed)


if __name__ == "__main__":
    unittest.main()
