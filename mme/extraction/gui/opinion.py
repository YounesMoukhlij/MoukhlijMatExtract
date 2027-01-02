# mme/extraction/gui/opinion.py
"""The window of the AI second opinion (mme.extraction.opinion): what this computer can run, the models to choose
from, their download, and the option itself, off until it is turned on here. It belongs to the Verify tab."""

from __future__ import annotations

import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable, Dict, Optional

from .. import opinion
from ..opinion import MODELS, TIGHT, TOO_LARGE, Computer, Model, Ollama, Settings, Unavailable
from . import layout, theme
from .widgets import WrapLabel

_GREEN, _ORANGE, _RED = "#1a7f37", "#d97706", "#b3261e"


class OpinionWindow(tk.Toplevel):
    """`changed()` is called when the option or the model changes; `scored(tag)` says how a model did on the values
    checked by hand."""

    def __init__(self, parent: tk.Misc, changed: Callable[[], None], scored: Callable[[str], str],
                 home: Optional[Path] = None, client: Optional[Ollama] = None, computer: Optional[Computer] = None):
        super().__init__(parent)
        self.title("AI second opinion (optional)")
        layout.over(self, parent)
        self._changed, self._scored, self._home = changed, scored, home
        self.client, self.computer = client or Ollama(), computer
        self.settings = Settings.load(home)
        self.installed: Optional[Dict[str, str]] = None  # None: Ollama does not answer
        self._stop: Optional[threading.Event] = None      # the download under way
        colours = theme.palette(self)
        self.bind("<Escape>", lambda event: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        body = ttk.Frame(self, padding=layout.MARGIN)
        body.pack(fill="both", expand=True)
        layout.wide(body, 740)

        WrapLabel(body, text="An AI model rereads the sentence of a value and says whether it agrees with the extraction: "
                             "is the number the right quantity, and of the right material? You decide: its opinion is shown "
                             "beside the value and never changes the data or the ranking.").pack(fill="x")
        WrapLabel(body, text="The model runs on this computer, with the free program Ollama: no text of your papers is sent "
                             "out. Small models make more mistakes than large ones.",
                  foreground=colours["muted"]).pack(fill="x", pady=(4, 6))

        line = ttk.Frame(body)
        line.pack(fill="x")
        self.ollama_said = ttk.Label(line, text="Looking for Ollama …")
        self.ollama_said.pack(side="left")
        ttk.Button(line, text="Look again", command=self.look).pack(side="right")
        self.site_button = ttk.Button(line, text="Get Ollama…", command=lambda: webbrowser.open(opinion.OLLAMA_SITE))
        self.computer_said = ttk.Label(body, text="This computer: …")
        self.computer_said.pack(fill="x", pady=(4, 8))

        table = ttk.Frame(body)
        table.pack(fill="x")
        table.columnconfigure(2, weight=1)
        for column, heading in enumerate(("Model", "Download", "On this computer", "")):
            ttk.Label(table, text=heading, foreground=colours["muted"]).grid(row=0, column=column, sticky="w", padx=(0, 14))
        self.model_var = tk.StringVar(value=self.settings.model)
        self.radios: Dict[str, ttk.Radiobutton] = {}
        self.fits: Dict[str, ttk.Label] = {}
        self.downloads: Dict[str, ttk.Button] = {}
        for row, model in enumerate(MODELS, start=1):
            radio = ttk.Radiobutton(table, text=model.name, value=model.tag, variable=self.model_var, command=self._choose)
            radio.grid(row=row, column=0, sticky="w", padx=(0, 14), pady=3)
            ttk.Label(table, text=model.download).grid(row=row, column=1, sticky="w", padx=(0, 14))
            fit = ttk.Label(table, text="…")
            fit.grid(row=row, column=2, sticky="w", padx=(0, 14))
            button = ttk.Button(table, text="Download", width=12, command=lambda m=model: self.download(m))
            button.grid(row=row, column=3, sticky="e")
            self.radios[model.tag], self.fits[model.tag], self.downloads[model.tag] = radio, fit, button

        self.progress_line = ttk.Frame(body)
        self.bar = ttk.Progressbar(self.progress_line, maximum=1.0)
        self.bar.pack(side="left", fill="x", expand=True)
        ttk.Button(self.progress_line, text="Stop", command=self.stop_download).pack(side="right", padx=(8, 0))
        self.said = tk.StringVar()
        self._said_label = WrapLabel(body, textvariable=self.said, foreground=colours["muted"])
        self._said_label.pack(fill="x", pady=(8, 0))

        self.enabled_var = tk.BooleanVar(value=self.settings.enabled)
        self.enabled_box = ttk.Checkbutton(body, text="Use the AI second opinion in the Verify tab", variable=self.enabled_var,
                                           command=self._choose)
        self.enabled_box.pack(anchor="w", pady=(12, 0))
        self.score_said = WrapLabel(body, text="", foreground=colours["muted"])
        self.score_said.pack(fill="x", pady=(6, 0))
        ttk.Button(body, text="Close", command=self.close).pack(side="bottom", anchor="e", pady=(8, 0))
        self._show()
        self.look()

    # ------------------------------------------------------------------ on a thread of its own
    def _work(self, work: Callable[[], object], then: Callable[[object], None]) -> None:
        """`work` on another thread, then `then` with its result (or its error) in the window's."""
        result: list = []

        def run() -> None:
            try:
                result.append(work())
            except Exception as error:  # pylint: disable=broad-except  # said in the window, not lost on a thread
                result.append(error)

        def wait() -> None:
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return
            if result:
                then(result[0])
            else:
                self.after(100, wait)
        threading.Thread(target=run, name="ai-opinion-window", daemon=True).start()
        self.after(50, wait)

    def look(self) -> None:
        """Ollama and its models, and the computer, as they are now."""
        def read() -> tuple:
            computer = self.computer or opinion.this_computer()
            try:
                return computer, self.client.version(), self.client.models()
            except Unavailable as error:
                return computer, str(error), None

        def show(found: object) -> None:
            if isinstance(found, Exception):
                self.said.set(f"The computer could not be read: {found}")
                return
            self.computer, version, self.installed = found
            self.ollama_said.configure(text=f"✓ Ollama is running ({version})" if self.installed is not None else f"✗ {version}",
                                       foreground=_GREEN if self.installed is not None else _RED)
            if self.installed is None:
                self.site_button.pack(side="right", padx=(0, 6))
                self.said.set("Install Ollama, start it, then “Look again”. Nothing is installed by this window.")
            else:
                self.site_button.pack_forget()
                self.said.set("")
            suggested = self.computer.suggested()
            if not self.model_var.get() and suggested is not None:  # shown chosen; kept once the person chooses
                self.model_var.set(suggested.tag)
            self._show()
        self._work(read, show)

    # ------------------------------------------------------------------ the models
    def _show(self) -> None:
        computer = self.computer
        if computer is not None:
            self.computer_said.configure(text=f"This computer: {computer.said()}")
        suggested = computer.suggested() if computer is not None else None
        for model in MODELS:
            here = self.installed is not None and model.tag in self.installed
            large = False
            if computer is not None:
                fit = computer.fit(model)
                large = fit == TOO_LARGE
                text = {TOO_LARGE: f"✗ too large (needs {model.needs_gb:.0f} GB of memory)",
                        TIGHT: "tight: close other programs"}.get(fit, "runs well")
                self.fits[model.tag].configure(text=text + (" · suggested" if model == suggested else ""),
                                               foreground=_RED if large else _ORANGE if fit == TIGHT else _GREEN)
            self.radios[model.tag].configure(state="disabled" if large else "normal")
            can = self.installed is not None and not here and not large and self._stop is None
            self.downloads[model.tag].configure(text="✓ downloaded" if here else "Download", state="normal" if can else "disabled")
        self.score_said.configure(text=self._scored(self.model_var.get()) if self.model_var.get() else "")

    def _choose(self) -> None:
        """The option or the model changed: it holds at once, for the values being asked too."""
        if self.enabled_var.get() and not self.model_var.get():
            self.enabled_var.set(False)
            self.said.set("Choose a model first.")
            return
        self.settings = Settings(self.enabled_var.get(), self.model_var.get())
        try:
            self.settings.save(self._home)
        except OSError as error:
            messagebox.showerror("AI second opinion", f"The choice could not be saved: {error}", parent=self)
            return
        if self.settings.enabled and self.installed is not None and self.settings.model not in self.installed:
            self.said.set(f"{self.settings.name} is not downloaded yet.")
        self._show()
        self._changed()

    # ------------------------------------------------------------------ the download
    def download(self, model: Model) -> None:
        """Only when the person asks, and says yes."""
        if self._stop is not None:
            return
        if self.computer is not None and not self.computer.room_for(model):
            messagebox.showwarning("Download", f"{model.name} takes {model.download} on the disk; only "
                                               f"{self.computer.disk_gb:.0f} GB are free.", parent=self)
            return
        if not messagebox.askyesno("Download", f"Download {model.name} ({model.download})?\n\nOllama keeps it on this computer "
                                               f"(to remove it: ollama rm {model.tag}).", parent=self):
            return
        stop = self._stop = threading.Event()
        far, started = [0.0], time.time()
        self.progress_line.pack(fill="x", pady=(10, 0), before=self._said_label)
        self.said.set(f"Downloading {model.name} …")

        def turn() -> None:
            try:
                if self._stop is not stop or not self.winfo_exists():
                    return
                self.bar.configure(value=far[0])
                self.said.set(f"Downloading {model.name} … {100 * far[0]:.0f} %")
                self.after(300, turn)
            except tk.TclError:
                return

        def done(result: object) -> None:
            self._stop = None
            self.progress_line.pack_forget()
            self.look()
            self._show()
            if isinstance(result, Exception):
                messagebox.showerror("Download", str(result), parent=self)
            elif not result:
                messagebox.showinfo("Download", "Stopped. Asked again, the download goes on from there.", parent=self)
            else:
                from .result_card import Outcome
                from .result_window import show_result
                show_result(self, Outcome(f"{model.name} is downloaded", detail="Choose it in this window, and tick “Use the "
                                          "AI second opinion in the Verify tab”.", started=started, step="AI model"))
            self._changed()
        self._show()
        self._work(lambda: self.client.download(model.tag, lambda share: far.__setitem__(0, share), stop), done)
        turn()

    def stop_download(self) -> None:
        if self._stop is not None:
            self._stop.set()

    def close(self) -> None:
        if self._stop is not None:
            if not messagebox.askyesno("Download", "Stop the download? Asked again, it goes on from there.", parent=self):
                return
            self.stop_download()
        self.destroy()


__all__ = ["OpinionWindow"]
