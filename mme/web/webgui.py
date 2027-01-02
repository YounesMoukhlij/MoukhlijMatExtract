# mme/web/webgui.py
"""The web side in a window: search the open sources, review, download the legal copies, extract
(the averageScrap window). Reached from the one project GUI (mme.app) or on its own with
`python -m mme.web gui`. Each time it opens it first asks for the contact e-mail and points to the
API keys, then to the Options; the window waits for the answer. tkinter is imported lazily so importing this module stays cheap."""

import os


def _window(parent):
    """A new top-level window: the application's root when there is no parent (standalone), else a
    child of the window that opened it (inside the project hub)."""
    import tkinter as tk
    if parent is not None:
        return tk.Toplevel(parent)
    from mme.extraction.crashlog import watch
    root = tk.Tk()
    watch(root)  # its own errors: written to a crash file, and said
    return root


def open_web(parent=None, job_path=None, output_dir=None, workers=None):
    """The Web scraping window, after the "Before you start" question (closing that closes the window).
    `job_path`, `output_dir`, `workers`: the options of `python -m mme.web gui` (default: those
    set in the window the last time; the first time, the job file configs/electrolyte/sse.yaml, made from the shipped one
    if missing, and the job's own results folder — WebScraping/web_output for it; about.output_for)."""
    from mme.web.averageScrap.about import ensure_default_job, starter_job
    from mme.web.averageScrap.gui.app import App
    from mme.web.averageScrap.job import load_env
    load_env()
    job = starter_job(job_path) if job_path else ensure_default_job()  # a fresh folder: the shipped job files
    if not job_path:
        job = _last_job() or job
    from mme.extraction.gui.layout import complete
    with complete(_window(parent)) as win:
        app = App(win, job if os.path.exists(job) else "", output_dir or "", workers)  # "": the job's own folder
    win.app = app  # a hook for the tests
    ask_before_start(win, app)
    return win


def _last_job():
    """The job file chosen in the window the last time, while it is still there; "" when there is none."""
    from mme.extraction.gui.remember import Remembered
    from mme.extraction.gui.widgets import short_path
    path = Remembered("web").get("job")
    return short_path(path) if isinstance(path, str) and os.path.isfile(path) else ""


def ask_before_start(win, app):
    """The question shown each time the window opens (the e-mail, the API keys). The window behind it
    waits until it is answered; cancelling it closes the window. Answered, the options are pointed to."""
    from mme.web.averageScrap.gui.dialogs import StartDialog
    question = StartDialog(win, on_continue=lambda: show_options_tip(win, app), on_cancel=app.close,
                           checker=app.key_checker)  # the keys file of the main folder
    _hold(question)
    return question


def show_options_tip(win, app):
    """After the question, each time the window opens: the window that points to the Options — until the person asks
    not to see it again (None then)."""
    from mme.web.averageScrap.gui.dialogs import OptionsTip, tip_wanted
    if not tip_wanted():
        return None
    tip = OptionsTip(win, on_open=app.panel.open_options, options_on=app.panel.options_note.get(),
                     on_never=lambda: app.panel.show_tip.set(False))
    _hold(tip)
    return tip


def _hold(dialog) -> None:
    """The window behind `dialog` waits until it is closed."""
    import tkinter as tk

    def hold() -> None:  # a grab needs the dialog on screen: try again until it is
        try:
            if dialog.winfo_exists():
                dialog.grab_set()
        except tk.TclError:
            if dialog.winfo_exists():
                dialog.after(100, hold)
    dialog.after_idle(hold)


def main(argv=None, job_path=None, output_dir=None, workers=None) -> None:
    """`python -m mme.web gui [--job FILE] [--output DIR] [--workers N] [--verbose]` (and `mme-web gui`):
    the Web scraping window on its own."""
    import logging
    from mme.extraction.about import enter_project_home
    if argv is not None:
        from mme.web.averageScrap.cli import parse_args
        args = parse_args(["gui", *argv])
        job_path, output_dir, workers = args.job, args.output, args.workers
        if args.verbose:
            logging.getLogger().setLevel(logging.DEBUG)
    from mme.extraction.about import found_here
    from mme.web.averageScrap.about import DEFAULT_JOB
    if job_path and job_path != DEFAULT_JOB:
        job_path = found_here(job_path)  # a job named on the command line: found before the move into the home
    enter_project_home("web", "dois")
    root = open_web(None, job_path, output_dir, workers)
    from mme.extraction.crashlog import run
    run(root)  # the loop, then the window closed cleanly
