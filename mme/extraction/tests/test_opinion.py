# mme/extraction/tests/test_opinion.py
"""The AI second opinion, against a stand-in for Ollama on this computer: no model is needed, none is downloaded."""

import json
import os
import shutil
import tempfile
import threading
import time
import tkinter as tk
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from mme.extraction import opinion, runcontrol
from mme.extraction.opinion import (AGREES, DISAGREES, MODELS, NOT_SAID, OTHER_MATERIAL, OTHER_QUANTITY, TIGHT, TOO_LARGE,
                                     UNSURE, WELL, Computer, Ollama, Opinions, Settings, Unavailable)
from mme.extraction.tests.test_gui import has_screen
from mme.extraction.verification import CORRECT, CORRECTED, ENERGY, IONIC, WRONG, Verifications, row_id
from mme.ranking.tests.test_selection import row, write_database

QUANTITY = "activation energy of ion transport"
SMALL = "qwen3.5:4b"


class FakeOllama:
    """Answers as Ollama does; `answer(question)` gives the two answers."""

    def __init__(self, test):
        self.asked, self.unloaded, self.pulled = [], [], []
        self.installed = {SMALL: "sha-4b"}
        self.answer = lambda body: {"quantity": QUANTITY, "material": NOT_SAID}
        self.slow = threading.Event()
        self.slow.set()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def reply(self, said, status=200):
                body = said if isinstance(said, bytes) else json.dumps(said).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self.reply({"version": "0.99"} if self.path == "/api/version" else
                           {"models": [{"name": n, "digest": d} for n, d in fake.installed.items()]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path == "/api/generate":
                    fake.unloaded.append(body["model"])
                    self.reply({"done": True})
                elif self.path == "/api/pull":
                    fake.pulled.append(body["model"])
                    lines = [{"status": "pulling manifest"}] + [
                        {"status": "pulling", "digest": "a", "total": 100, "completed": n} for n in (10, 100)] + [
                        {"status": "success"}]
                    fake.installed[body["model"]] = "sha-new"
                    self.reply("\n".join(map(json.dumps, lines)).encode())
                elif body["model"] not in fake.installed:
                    self.reply({"error": f"model '{body['model']}' not found"}, 404)
                else:
                    fake.slow.wait(10)
                    fake.asked.append(body)
                    said = fake.answer(body)
                    self.reply({"message": {"content": said if isinstance(said, str) else json.dumps(said)}})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        test.addCleanup(self.server.server_close)
        test.addCleanup(self.server.shutdown)
        test.addCleanup(self.slow.set)
        self.host = f"127.0.0.1:{self.server.server_address[1]}"


def value(sentence, material, number, paper="A.pdf", **more):
    return {**row(material, str(number), paper, composition="", mobile_ion="Li+"), "sentence": sentence, "title": "",
            "raw_value": f"{number} eV", "energy_kind": "arrhenius", "extracted_from": "Text", "source": "Text", **more}


TWO = "Al doping lowered the activation energy of LLZO from 0.36 eV to 0.29 eV in Al-doped LLZO."


class WhatRuns(unittest.TestCase):
    def test_the_models_this_computer_can_run(self):
        fits = {gb: [Computer(gb * 1.073741824).fit(m) for m in MODELS] for gb in (4, 8, 16, 32, 64)}
        self.assertEqual(set(fits[4]), {TOO_LARGE})
        self.assertEqual(fits[8], [WELL, TIGHT, TOO_LARGE, TOO_LARGE, TOO_LARGE])
        self.assertEqual(fits[16], [WELL, WELL, WELL, TOO_LARGE, TOO_LARGE])
        self.assertEqual(fits[32], [WELL, WELL, WELL, TIGHT, TIGHT])
        self.assertEqual(set(fits[64]), {WELL})
        suggested = {gb: getattr(Computer(gb * 1.073741824).suggested(), "tag", None) for gb in (4, 8, 16, 32)}
        self.assertEqual(suggested, {4: None, 8: "qwen3.5:4b", 16: "qwen3.5:9b", 32: "qwen3.5:27b"})

    def test_a_graphics_card_counts_and_an_unknown_memory_forbids_nothing(self):
        self.assertEqual(Computer(17, graphics_gb=51).fit(MODELS[-1]), WELL)
        self.assertEqual(Computer(0).fit(MODELS[-1]), WELL)
        self.assertIsNone(Computer(0).suggested())

    def test_room_on_the_disk(self):
        self.assertFalse(Computer(8, disk_gb=5).room_for(MODELS[1]))
        self.assertTrue(Computer(8, disk_gb=13).room_for(MODELS[1]))

    def test_this_computer_is_read(self):
        found = opinion.this_computer()
        self.assertGreater(found.memory_gb, 1)
        self.assertGreater(found.disk_gb, 0)

    def test_only_an_ollama_of_this_computer_is_spoken_to(self):
        for said, address in (("", "http://127.0.0.1:11434"), ("0.0.0.0:9000", "http://127.0.0.1:9000"),
                              ("http://localhost:8000", "http://127.0.0.1:8000"),
                              ("cluster.example.org:9000", "http://127.0.0.1:11434"), ("bad:port", "http://127.0.0.1:11434")):
            with mock.patch.dict(os.environ, {"OLLAMA_HOST": said}):
                self.assertEqual(opinion.local_address(), address, said)


class Questions(unittest.TestCase):
    def test_every_material_named_is_offered_and_the_choice_of_the_extraction_is_not_told(self):
        asked = opinion.question(value(TWO, "Li7La3Zr2O12", 0.29), ENERGY)
        names = list(asked.materials)
        self.assertEqual(names, ["Al-doped LLZO = Al-doped Li7La3Zr2O12", "LLZO = Li7La3Zr2O12", OTHER_MATERIAL, NOT_SAID])
        other = opinion.question(value(TWO, "Al-doped Li7La3Zr2O12", 0.29), ENERGY)
        self.assertEqual(asked.text, other.text)
        self.assertIn("0.29 eV", asked.text)
        self.assertEqual(asked.schema()["properties"]["material"]["enum"], names)

    def test_a_material_the_sentence_does_not_name_is_offered_too(self):
        asked = opinion.question(value("It was 0.29 eV for NZSP-2.", "Li3PS4", 0.29), ENERGY,
                                 [("NZSP-2", "Na3Zr2Si2PO12", frozenset({"Na"}))])
        self.assertIn("Li3PS4", asked.materials)
        self.assertIn("NZSP-2 = Na3Zr2Si2PO12", asked.materials)

    def test_a_value_of_a_table_says_its_row_and_column(self):
        asked = opinion.question(value("Table 1. Properties.", "Li6.4La3Zr1.4Ta0.6O12", 0.7, extracted_from="Table",
                                       raw_value="0.70", source="Table 1, row: LLZTO | column: Ea [eV]"), ENERGY)
        self.assertIn("The number stands in: Table 1, row: LLZTO | column: Ea [eV]", asked.text)
        self.assertIn("0.70 (that is 0.7 eV)", asked.text)
        self.assertIn("LLZTO = Li6.4La3Zr1.4Ta0.6O12", asked.materials)

    def test_the_answers_against_the_extraction(self):
        def judged(material, quantity=QUANTITY, **more):
            r = value(TWO, "Li7La3Zr2O12", 0.29, **more)
            asked = opinion.question(r, ENERGY)
            return opinion.judge(r, ENERGY, asked, quantity, material)
        llzo, doped = "LLZO = Li7La3Zr2O12", "Al-doped LLZO = Al-doped Li7La3Zr2O12"
        self.assertEqual(judged(llzo), AGREES)
        self.assertEqual(judged(doped), DISAGREES)
        self.assertEqual(judged(OTHER_MATERIAL), DISAGREES)
        self.assertEqual(judged(NOT_SAID), UNSURE)
        self.assertEqual(judged(llzo, NOT_SAID), UNSURE)
        self.assertEqual(judged(NOT_SAID, OTHER_QUANTITY), DISAGREES)
        # the extraction itself says it is the energy of a reaction: another quantity, as the model says
        self.assertEqual(judged(llzo, OTHER_QUANTITY, energy_kind="reaction"), AGREES)
        self.assertEqual(judged(llzo, energy_kind="reaction"), DISAGREES)

    def test_a_series_is_not_held_against_its_member(self):
        r = value("Li1+xAlxTi2-x(PO4)3 reached 0.30 eV.", "Li1.3Ti1.7Al0.3(PO4)3", 0.3,
                  composition='{"Li": 1.3, "Al": 0.3, "Ti": 1.7, "P": 3, "O": 12}')
        asked = opinion.question(r, ENERGY)
        series = next(n for n in asked.materials if n.startswith("Li1+x"))
        self.assertEqual(opinion.judge(r, ENERGY, asked, QUANTITY, series), UNSURE)


class Base(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, True)
        self.fake = FakeOllama(self)
        patched = mock.patch.dict(os.environ, {"OLLAMA_HOST": self.fake.host})
        patched.start()
        self.addCleanup(patched.stop)
        self.rows = [value(TWO, "Li7La3Zr2O12", 0.29), value(TWO, "Li7La3Zr2O12", 0.36),
                     value("Li6PS5Cl has an activation energy of 0.25 eV.", "Li6PS5Cl", 0.25, "B.pdf")]
        self.db = write_database(self.home / "db", self.rows, columns=list(self.rows[0]))
        self.ids = [row_id(r) for r in self.rows]
        Settings(True, SMALL).save(self.home)

    @staticmethod
    def reads(body):
        """A model that reads well."""
        text = body["messages"][1]["content"]
        names = body["format"]["properties"]["material"]["enum"]
        wanted = "Li6PS5Cl" if "0.25 eV" in text else "Al-doped LLZO" if "The number: 0.29" in text else "LLZO"
        return {"quantity": QUANTITY, "material": next(n for n in names if n.startswith(wanted))}


class Asking(Base):
    def ask(self, stop=None, told=lambda key: None):
        self.opinions = Opinions.of(self.db, self.home)
        return opinion.ask_all(self.rows, self.opinions, self.db, stop or runcontrol.RunControl(), told, self.home)

    def test_asked_answered_kept_and_the_memory_given_back(self):
        self.fake.answer = self.reads
        told = []
        self.assertEqual(self.ask(told=told.append), "")
        self.assertEqual(told, self.ids)
        kept = Opinions.of(self.db, self.home)
        self.assertEqual([kept.get(i) for i in self.ids], [DISAGREES, AGREES, AGREES])
        record = kept.record(self.ids[0])
        self.assertEqual((record["model"], record["model_version"]), (SMALL, "sha-4b"))
        self.assertIn("Al doping lowered", record["question"])
        self.assertEqual(self.fake.unloaded, [SMALL])
        body = self.fake.asked[0]
        self.assertEqual((body["think"], body["options"]["temperature"], body["stream"]), (False, 0, False))
        # nothing is written in the database, nor in the checks
        self.assertFalse((self.home / "Verification").exists())
        self.assertEqual(sorted(p.name for p in (self.home / "AI opinions").iterdir()),
                         ["db.activation_energy.csv", "settings.json"])

    def test_an_answer_is_added_without_writing_the_others_again(self):
        self.fake.answer = self.reads
        with mock.patch.object(Opinions, "_save", autospec=True, side_effect=Opinions._save) as whole:
            self.assertEqual(self.ask(), "")
        self.assertEqual(whole.call_count, 1)  # the first answer of the run; the two others are added after it
        self.assertEqual(self.opinions.path.read_text(encoding="utf-8").count("value_id"), 1)

    def test_a_line_cut_by_a_crash_is_asked_again_and_the_file_is_whole_again(self):
        self.fake.answer = self.reads
        self.ask()
        path = self.opinions.path
        whole = path.read_bytes()
        path.write_bytes(whole[:-30])
        self.assertEqual(len(Opinions.of(self.db, self.home)), 2)
        self.assertEqual(self.ask(), "")
        kept = Opinions.of(self.db, self.home)
        self.assertEqual([kept.get(i) for i in self.ids], [DISAGREES, AGREES, AGREES])

    def test_an_answer_out_of_the_list_is_no_opinion(self):
        self.fake.answer = lambda body: {"quantity": QUANTITY, "material": "Unobtainium"}
        self.assertEqual(self.ask(), "")
        self.assertEqual(len(self.opinions), 0)
        self.fake.answer = lambda body: "not JSON"
        self.rows = self.rows * 2
        self.assertIn("choose another", self.ask())

    def test_turned_off_or_another_model_holds_from_the_next_value(self):
        self.fake.installed["qwen3.5:2b"] = "sha-2b"

        def told(key):
            if key == self.ids[0]:
                Settings(True, "qwen3.5:2b").save(self.home)
            else:
                Settings(False, "qwen3.5:2b").save(self.home)
        self.assertEqual(self.ask(told=told), "turned off")
        self.assertEqual([body["model"] for body in self.fake.asked], [SMALL, "qwen3.5:2b"])
        self.assertEqual(self.fake.unloaded, [SMALL, "qwen3.5:2b"])

    def test_a_step_that_runs_has_the_memory_first(self):
        self.addCleanup(runcontrol.register_step(lambda: True, lambda: None))
        self.assertIn("a step of the program is running", self.ask())
        self.assertEqual(self.fake.asked, [])

    def test_no_ollama_or_no_model_is_said(self):
        self.fake.installed.clear()
        self.assertIn("Qwen3.5 4B is not downloaded", self.ask())
        with mock.patch.dict(os.environ, {"OLLAMA_HOST": "127.0.0.1:1"}):
            self.assertIn("Ollama is not running", self.ask())

    def test_stopped(self):
        stop = runcontrol.RunControl()
        self.assertEqual(self.ask(stop, lambda key: stop.set()), "stopped")
        self.assertEqual(len(Opinions.of(self.db, self.home)), 1)

    def test_a_download_tells_how_far_it_is(self):
        told = []
        self.assertTrue(Ollama().download("qwen3.5:2b", told.append, threading.Event()))
        self.assertEqual(told, [0.1, 1.0])
        stopped = threading.Event()
        stopped.set()
        self.assertFalse(Ollama().download("qwen3.5:2b", told.append, stopped))
        with mock.patch.dict(os.environ, {"OLLAMA_HOST": "127.0.0.1:1"}), self.assertRaises(Unavailable):
            Ollama().version()

    def test_the_score_on_the_values_checked(self):
        self.fake.answer = self.reads
        self.ask()
        checks = Verifications.of(self.db, self.home)
        self.assertIn("Not tested yet", opinion.score(checks, self.opinions, self.ids, SMALL).said())
        checks.set(self.rows[0], CORRECTED, {"material_formula": "Al-doped Li7La3Zr2O12"})
        checks.set(self.rows[1], CORRECT)
        checks.set(self.rows[2], WRONG)
        found = opinion.score(checks, self.opinions, self.ids, SMALL)
        self.assertEqual((found.right_agrees, found.wrong_disagrees, found.wrong_agrees, found.values), (1, 1, 1, 3))
        self.assertIn("agreed with 1 of 1 right ones, disagreed with 1 of 2 wrong ones", found.said())
        self.assertIn("Too few", found.said())
        self.assertEqual(opinion.score(checks, self.opinions, self.ids, "qwen3.5:2b").values, 0)

    def test_off_unless_turned_on_and_a_damaged_file_is_off(self):
        self.assertFalse(Settings.load(self.home / "elsewhere").enabled)
        (self.home / "AI opinions" / "settings.json").write_text('{"enabled": true, "model": "someone/else"}')
        self.assertEqual(Settings.load(self.home).model, "")
        (self.home / "AI opinions" / "settings.json").write_text("[1")
        self.assertFalse(Settings.load(self.home).enabled)

    def test_the_other_properties_have_a_question_of_their_own(self):
        r = {**value("Li6PS5Cl conducts at 3.1 mS/cm.", "Li6PS5Cl", ""), "ionic_conductivity_S_cm": "0.0031"}
        asked = opinion.question(r, IONIC)
        self.assertEqual(asked.quantities[0], "ionic conductivity")
        self.assertEqual(Opinions.of(self.db, self.home, IONIC).path.name, "db.ionic_conductivity.csv")


@unittest.skipUnless(has_screen(), "the window needs a screen")
class Window(Base):
    def setUp(self):
        super().setUp()
        from mme.extraction.gui import opinion as window, verify
        self.verify, self.window = verify, window
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.root.geometry("1200x800")
        self.addCleanup(self.root.destroy)

    def open(self):
        view = self.verify.VerifyView(self.root, lambda: str(self.db), lambda: [], verifications=self.home)
        view.pack(fill="both", expand=True)
        view.show()
        self.assertTrue(view.wait_loaded())
        return view

    def until(self, true, timeout=10):
        end = time.monotonic() + timeout
        while not true() and time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)
        self.assertTrue(true())

    def test_nothing_of_it_is_shown_while_it_is_off(self):
        Settings(False, SMALL).save(self.home)
        view = self.open()
        self.assertFalse(view.ai_line.winfo_manager())
        self.assertNotIn("ai", view.table.tree.cget("displaycolumns"))
        self.assertNotIn(self.verify.AI_DISAGREES, view.boxes["set"].cget("values"))
        self.assertEqual(self.fake.asked, [])

    def test_asked_from_the_tab_the_answers_beside_the_values(self):
        self.fake.answer = self.reads
        view = self.open()
        self.assertTrue(view.ai_line.winfo_manager())
        self.assertIn("3 of the values listed", view.ai_said.get())
        view.ask_button.invoke()
        self.assertTrue(view.wait_asked())
        self.assertEqual([view.table.tree.set(i, "ai") for i in self.ids], [DISAGREES, AGREES, AGREES])
        self.assertIn("2 agree, 1 disagree", view.ai_said.get())
        result = view.winfo_toplevel()._mme_result.results["AI opinion"].outcome
        self.assertEqual([s.value for s in result.stats], ["2", "1", "0"])
        self.assertEqual(str(view.ask_button.cget("state")), "disabled")
        view.set_var.set(self.verify.AI_DISAGREES)
        view.fill()
        self.assertEqual(view.table.tree.get_children(), (self.ids[0],))
        self.assertIn("AI (Qwen3.5 4B): disagrees", view.details.get("1.0", "end"))
        self.assertEqual(len(view.store), 0)  # no check was made

    def test_stop_and_the_list_read_again_meanwhile(self):
        self.fake.answer = self.reads
        view = self.open()
        self.fake.slow.clear()
        view.ask_button.invoke()
        self.assertEqual(view.ask_button.cget("text"), "Stop")
        view.show()
        self.assertTrue(view.wait_loaded())
        self.fake.slow.set()
        self.assertTrue(view.wait_asked())
        self.assertEqual([view.table.tree.set(i, "ai") for i in self.ids], [DISAGREES, AGREES, AGREES])

        Settings(True, "qwen3.5:2b").save(self.home)
        self.fake.installed["qwen3.5:2b"] = "sha-2b"
        view._ai_changed()
        self.fake.slow.clear()
        view.ask_button.invoke()
        view.ask_button.invoke()
        self.fake.slow.set()
        self.assertTrue(view.wait_asked())
        self.assertIn("Stopped", view.ai_said.get())

    def settings_window(self, computer, **more):
        self.changed = []
        window = self.window.OpinionWindow(self.root, lambda: self.changed.append(1), lambda tag: f"score of {tag}", self.home,
                                           computer=computer, **more)
        self.until(lambda: "Looking" not in window.ollama_said.cget("text"))
        return window

    def test_all_the_models_are_shown_those_too_large_cannot_be_chosen(self):
        Settings().save(self.home)
        window = self.settings_window(Computer(8.59, 14))
        self.assertEqual(list(window.radios), [m.tag for m in MODELS])
        states = [str(r.cget("state")) for r in window.radios.values()]
        self.assertEqual(states, ["normal", "normal", "disabled", "disabled", "disabled"])
        self.assertIn("suggested", window.fits[SMALL].cget("text"))
        self.assertIn("too large", window.fits["gemma4:31b"].cget("text"))
        self.assertIn("downloaded", window.downloads[SMALL].cget("text"))
        self.assertEqual(window.model_var.get(), SMALL)
        self.assertFalse(Settings.load(self.home).enabled)  # looking at it turns nothing on
        window.enabled_box.invoke()
        self.assertEqual(Settings.load(self.home), Settings(True, SMALL))
        self.assertEqual((self.changed, self.fake.pulled), ([1], []))

    def test_a_download_only_when_the_person_says_yes(self):
        window = self.settings_window(Computer(8.59, 14))
        button = window.downloads["qwen3.5:2b"]
        with mock.patch.object(self.window.messagebox, "askyesno", return_value=False):
            button.invoke()
        self.assertEqual(self.fake.pulled, [])
        with mock.patch.object(self.window.messagebox, "askyesno", return_value=True):
            button.invoke()
            self.until(lambda: "downloaded" in button.cget("text"))
        self.assertEqual(self.fake.pulled, ["qwen3.5:2b"])

    def test_no_room_on_the_disk_nothing_is_downloaded(self):
        window = self.settings_window(Computer(8.59, 3))
        with mock.patch.object(self.window.messagebox, "showwarning") as said:
            window.downloads["qwen3.5:2b"].invoke()
        self.assertIn("only 3 GB are free", said.call_args.args[1])
        self.assertEqual(self.fake.pulled, [])

    def test_without_ollama_it_says_where_to_get_it(self):
        window = self.settings_window(Computer(8.59, 14), client=Ollama("http://127.0.0.1:1"))
        self.assertIn("Ollama is not running", window.ollama_said.cget("text"))
        self.assertTrue(window.site_button.winfo_manager())
        self.assertTrue(all(str(b.cget("state")) == "disabled" for b in window.downloads.values()))


if __name__ == "__main__":
    unittest.main()
