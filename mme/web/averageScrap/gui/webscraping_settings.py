# mme/web/averageScrap/gui/webscraping_settings.py
"""“Webscraping settings…” of the web window: how the papers the searches found are chosen.

The selection criterion (screen.relevance_score) is turned on or off here. On, a paper is proposed only when its
relevance score S = 2·n_title + n_abstract − 3·n_excluded reaches the minimum score, with a topic word and a property
word found (screening.py). Off, the score is still worked out and shown, but it decides nothing. The choice is saved
in the job file, so the terminal (mme-web) and a later session follow it too. Once saved, the web window asks whether
to decide again the papers scored before and not downloaded (the ones the score skipped, when it is turned off).

"Download the papers the screening rejected" (screen.approve_rejected) is set here too: the papers the score leaves out
are approved for download all the same, at the end of every search and when a download starts — those an earlier
search rejected included (Harvest.approve_rejected)."""

from __future__ import annotations

import dataclasses
import os
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from mme.extraction.gui import layout
from mme.extraction.gui.dialogs import Dialog
from mme.extraction.gui.single import once
from mme.extraction.gui.widgets import WrapLabel

from ..job import dump_job, load_job, read_comments
from .job_dialog import _tell_saved, write_job

TITLE = "Webscraping settings"
_GREY = "#888888"


@once("webscraping-settings", "The webscraping settings")
def open_webscraping_settings(parent: tk.Misc, path: str, on_saved: Callable[[str], None]) -> "WebscrapingSettings | None":
    """The settings window for the job file at `path`, or None (and the reason shown) when it cannot be read."""
    try:
        job = load_job(path)
    except (OSError, ValueError) as error:
        messagebox.showerror(TITLE, f"{path} cannot be read:\n\n{error}", parent=parent)
        return None
    return WebscrapingSettings(parent, path, job.screen.relevance_score, job.screen.min_score, on_saved,
                               approve_rejected=job.screen.approve_rejected, xml=job.fetch.xml,
                               xml_database=job.fetch.xml_database)


class WebscrapingSettings(Dialog):
    def __init__(self, parent: tk.Misc, path: str, relevance_score: bool, min_score: float,
                 on_saved: Callable[[str], None], approve_rejected: bool = False,
                 xml: bool = True, xml_database: bool = False):
        super().__init__(parent, f"{TITLE} — {os.path.basename(path)}")
        layout.wide(self.body, 640)
        self.path, self._on_saved = path, on_saved
        WrapLabel(self.body, justify="left",
                  text=f"Saved in {os.path.abspath(path)}. A step under way follows them from its next checkpoint; the next search and re-screen use them too.").pack(fill="x")

        ttk.Label(self.body, text="Selection criterion", font=("TkDefaultFont", 12, "bold")).pack(
            anchor="w", pady=(14, 2))
        self.relevance_score = tk.BooleanVar(value=relevance_score)
        ttk.Checkbutton(self.body, variable=self.relevance_score, command=self._explain,
                        text="Choose the papers by their relevance score").pack(anchor="w")
        WrapLabel(self.body, justify="left", foreground=_GREY,
                  text="S = 2 × (topic and property words in the title) + 1 × (those only in the abstract) "
                       "− 3 × (excluded words). Each word counts once."
                  ).pack(fill="x", padx=(22, 0), pady=(2, 0))
        self.explanation = tk.StringVar()
        WrapLabel(self.body, justify="left", textvariable=self.explanation).pack(fill="x", pady=(10, 0))
        self._min_score = min_score
        self._explain()
        WrapLabel(self.body, justify="left", foreground=_GREY,
                  text="The words and the minimum score are set in “Search settings…” → “3 · Which papers”. "
                       "Turned on or off, it asks whether to check again the papers scored already and not "
                       "downloaded; “Re-screen with the settings…” does it at any time. Changed during a download, the "
                       "download under way follows it at once."
                  ).pack(fill="x", pady=(10, 0))

        ttk.Label(self.body, text="Rejected papers", font=("TkDefaultFont", 12, "bold")).pack(anchor="w", pady=(14, 2))
        self.approve_rejected = tk.BooleanVar(value=approve_rejected)
        ttk.Checkbutton(self.body, variable=self.approve_rejected,
                        text="Download the papers the screening rejected").pack(anchor="w")
        WrapLabel(self.body, justify="left", foreground=_GREY,
                  text="At the end of every search, and when “3 · Download” starts, every paper the screening left out "
                       "is approved for download — those rejected by earlier searches too — and the download takes "
                       "them. Retracted papers, duplicates, papers no free copy is known for (unless kept in “Search "
                       "settings…”) and the no you set by hand stay out. With many papers rejected, the download "
                       "takes long."
                  ).pack(fill="x", padx=(22, 0), pady=(2, 0))

        ttk.Label(self.body, text="Publisher's XML", font=("TkDefaultFont", 12, "bold")).pack(anchor="w", pady=(14, 2))
        self.xml = tk.BooleanVar(value=xml)
        self.xml_database = tk.BooleanVar(value=xml_database)
        ttk.Checkbutton(self.body, variable=self.xml, command=self._xml_changed,
                        text="Get the XML of the open-access papers (Europe PMC)").pack(anchor="w")
        self._database_tick = ttk.Checkbutton(self.body, variable=self.xml_database,
                                              text="Also for the papers of the database whose PDF was deleted")
        self._database_tick.pack(anchor="w", padx=(22, 0))
        WrapLabel(self.body, justify="left", foreground=_GREY,
                  text="At the end of “3 · Download”. The next extraction reads these papers from the XML, those read from "
                       "their PDF before included: tables and powers of ten come out right more often. A paper with "
                       "values you checked by hand is not read again."
                  ).pack(fill="x", padx=(22, 0), pady=(2, 0))
        self._xml_changed()

        buttons = ttk.Frame(self.body)
        buttons.pack(fill="x", side="bottom", pady=(12, 0))
        ttk.Button(buttons, text="Save", command=self._save).pack(side="right")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=6)

    def _xml_changed(self) -> None:
        self._database_tick.state(["!disabled" if self.xml.get() else "disabled"])

    def _explain(self) -> None:
        if self.relevance_score.get():
            self.explanation.set(
                f"On: a paper is proposed when S reaches the minimum score ({self._min_score:g}) and its title or "
                "abstract has a topic word and a property word. Retracted papers, and papers no free copy is known "
                "for (unless kept in “Search settings…”), are left out.")
        else:
            self.explanation.set(
                "Off: the score is still worked out and shown, but it decides nothing. Every paper found is proposed, "
                "except retracted papers and papers no free copy is known for (unless kept in “Search settings…”). "
                "No missing abstract is looked up. With tens of thousands of papers found, the download takes long.")

    def _save(self) -> None:
        # The file as it is now (another window may have saved it since this one opened), with only this setting changed.
        try:
            job = load_job(self.path)
        except (OSError, ValueError) as error:
            messagebox.showerror(TITLE, f"{self.path} cannot be read:\n\n{error}", parent=self)
            return
        job = dataclasses.replace(job, screen=dataclasses.replace(job.screen,
                                                                  relevance_score=self.relevance_score.get(),
                                                                  approve_rejected=self.approve_rejected.get()),
                                  fetch=dataclasses.replace(job.fetch, xml=self.xml.get(),
                                                            xml_database=self.xml_database.get()))
        headings, notes = read_comments(self.path)
        if not write_job(self, self.path, dump_job(job, headings, notes), TITLE):
            return
        self._on_saved(self.path)
        _tell_saved(self.path)
        self.destroy()
