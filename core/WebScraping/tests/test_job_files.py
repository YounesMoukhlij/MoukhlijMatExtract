# WebScraping/tests/test_job_files.py
"""Every job file shipped (configs/electrolyte, cathode and anode) is a job the program can run: it loads, it has its own folders and DOI
list, it names words to screen with, and it carries no one's e-mail. CI runs it on each change of a job file."""

import os
import unittest
from collections import Counter

import mme_home
from WebScraping.averageScrap.about import ANODE_JOBS, CATHODE_JOBS, FAMILY_JOBS, output_for
from WebScraping.averageScrap.job import load_job

CONFIGS = mme_home.folder(mme_home.CONFIGS)
FILES = mme_home.shipped(mme_home.CONFIGS)  # "electrolyte/garnet.yaml", …


class ShippedJobFileTests(unittest.TestCase):
    def setUp(self):
        self.jobs = {name: load_job(os.path.join(CONFIGS, name)) for name in FILES}

    def test_every_family_and_domain_job_is_shipped(self):
        self.assertEqual(FILES, sorted([*(f"electrolyte/{name}.yaml" for name in ("sse", *FAMILY_JOBS)),
                                        *(f"cathode/{name}.yaml" for name in ("cathode", *CATHODE_JOBS)),
                                        *(f"anode/{name}.yaml" for name in ("anode", *ANODE_JOBS))]))

    def test_each_is_in_the_folder_of_its_domain_under_a_name_of_its_own(self):
        for name, job in self.jobs.items():
            with self.subTest(name):
                self.assertEqual(os.path.dirname(name), job.extract.domain)
        self.assertEqual(len({os.path.basename(name) for name in FILES}), len(FILES))

    def test_each_electrode_job_is_of_its_domain_and_keeps_its_own_folders(self):
        for domain, names in (("cathode", CATHODE_JOBS), ("anode", ANODE_JOBS)):
            for name in names:
                with self.subTest(name):
                    job = self.jobs[f"{domain}/{name}.yaml"]
                    self.assertEqual((job.name, job.extract.domain), (name, domain))
                    self.assertEqual(output_for(job), os.path.join("WebScraping", f"web_output_{name}"))
                    self.assertTrue(job.search.doi_list.endswith(f"dois_{name}.csv"))
                    self.assertGreaterEqual(len(job.search.queries), 40)
                    self.assertGreaterEqual(len(job.screen.topic_words), 15)

    def test_each_loads_with_queries_and_words_to_screen_with(self):
        for name, job in self.jobs.items():
            with self.subTest(name):
                self.assertTrue(job.search.queries, "no query")
                self.assertTrue(job.screen.topic_words, "no topic word")
                self.assertTrue(job.screen.property_words, "no property word")
                self.assertFalse(set(map(str.lower, job.screen.topic_words)) & set(map(str.lower, job.screen.exclude_words)),
                                 "a word both wanted and excluded")
                self.assertFalse(job.contact_email, "a personal e-mail in a shipped file")

    def test_no_two_jobs_share_a_folder_or_a_doi_list(self):
        for what, value in (("PDF folder", lambda j: os.path.normpath(j.fetch.folder)),
                            ("results folder", lambda j: os.path.normpath(output_for(j))),
                            ("DOI list", lambda j: os.path.normpath(j.search.doi_list))):
            counts = Counter(value(job) for job in self.jobs.values())
            with self.subTest(what):
                self.assertEqual([v for v, n in counts.items() if n > 1], [], f"a {what} shared by two jobs")

    def test_each_has_no_query_twice(self):
        for name, job in self.jobs.items():
            with self.subTest(name):
                repeated = [q for q, n in Counter(q.strip().lower() for q in job.search.queries).items() if n > 1]
                self.assertEqual(repeated, [])


if __name__ == "__main__":
    unittest.main()
