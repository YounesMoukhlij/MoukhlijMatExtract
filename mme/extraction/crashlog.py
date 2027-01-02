# mme/extraction/crashlog.py
"""When the program fails where it should not: the whole story written to a file a person can send with a report.

    ~/MoukhlijMatExtract/logs/crash_<date>_<time>.log     (the temporary folder when the main folder is not made)

It holds the version, the command, the Python, Tk and system it ran on, and the traceback — never a key or the
contents of .env. Every command installs it (about.enter_project_home), and every window passes its own errors to
it (watch).

A file the computer does not let the program write (a full disk, a folder without the right to write) is no failure of
the program: one sentence says what to do about it (refusal), and the traceback stays in the file."""

from __future__ import annotations

import errno
import logging
import os
import platform
import sqlite3
import sys
import tempfile
import threading
import traceback
from datetime import datetime
from pathlib import Path
from typing import Optional

_INSTALLED = {"where": ""}


def _folder() -> Path:
    from . import about
    home = Path(about.PROJECT_HOME)
    return home / "logs" if home.is_dir() else Path(tempfile.gettempdir()) / "MoukhlijMatExtract-logs"


def report(exc_type, exc, tb, where: str = "") -> Optional[Path]:
    """Writes one crash; returns the file (None when even that could not be written)."""
    from .about import version_text
    from .keysafe import hide_keys
    try:
        tk = ""
        if "tkinter" in sys.modules:
            tk = f"Tk {sys.modules['tkinter'].TkVersion}"
        lines = [f"{version_text(where or _INSTALLED['where'])} — crash report",
                 f"When: {datetime.now().isoformat(timespec='seconds')}",
                 f"Command: {' '.join([os.path.basename(sys.argv[0]), *sys.argv[1:]]) if sys.argv else ''}",
                 f"Python {platform.python_version()} ({platform.python_implementation()}) · {tk} · "
                 f"{platform.platform()}",
                 f"Thread: {threading.current_thread().name}", "",
                 "".join(traceback.format_exception(exc_type, exc, tb))]
        folder = _folder()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"crash_{datetime.now():%Y%m%d_%H%M%S_%f}.log"
        path.write_text(hide_keys("\n".join(lines)), encoding="utf-8")
        return path
    except Exception:  # a crash report must never cause a second crash
        return None


_FULL = (errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC))
_NO_RIGHT = (errno.EACCES, errno.EPERM)
_SQLITE = {sqlite3.SQLITE_FULL: errno.ENOSPC, sqlite3.SQLITE_READONLY: errno.EACCES, sqlite3.SQLITE_CANTOPEN: errno.EACCES}


def _refused(error: BaseException) -> Optional[int]:
    """The errno of a file the computer refused, also when it was the list of papers (SQLite has its own errors)."""
    if isinstance(error, sqlite3.Error):
        return _SQLITE.get((getattr(error, "sqlite_errorcode", None) or 0) & 0xFF)
    return error.errno if isinstance(error, OSError) else None


def disk_full(error: BaseException) -> bool:
    """Whether nothing more can be written: the next file would fail as this one did."""
    return _refused(error) in (*_FULL, errno.EROFS)


def refusal(error: BaseException) -> str:
    """One sentence for a file the computer refuses — the disk full or read-only, no right to use the folder —, with
    what to do; "" for any other error."""
    if isinstance(error, PermissionError) and error.errno is None:  # said already where it happened (safefile)
        return str(error)
    code = _refused(error)
    if code not in (*_FULL, *_NO_RIGHT, errno.EROFS):
        return ""
    name = ("the list of papers of this job" if isinstance(error, sqlite3.Error) else
            str(error.filename2 or error.filename or ""))
    if code in _FULL:
        return (f"the disk is full: {name or 'a file'} could not be written. Free some space, then start again: what "
                "was saved before is kept.")
    if code == errno.EROFS:
        return f"{name or 'the folder'} is on a disk that can only be read. Choose a folder on another disk."
    privacy = (" On a Mac, also look at System Settings → Privacy & Security → Files and Folders."
               if sys.platform == "darwin" and code == errno.EPERM else "")
    return (f"this computer does not let the program use {name or 'a file'}. Choose another folder, or give yourself "
            f"the right to read and write in this one.{privacy}")


def plainly(error: BaseException) -> str:
    """An error as a window says it: the sentence of `refusal`, or its kind and its message."""
    said = refusal(error)
    return said[:1].upper() + said[1:] if said else f"{type(error).__name__}: {error}"


def step_failed(what: str, error: BaseException) -> str:
    """A step of a window that failed, in the log: with its traceback, or the sentence alone when the computer refused
    a file. Returns what the window says. Called where the error is caught."""
    said = plainly(error)
    if refusal(error):
        logging.error(f"{what} stopped. {said}")
    else:
        logging.getLogger(__name__).exception(f"{what} failed")
    return said


def _said(path: Optional[Path]) -> str:
    return (f"The details are in {path} — please send that file with your report." if path
            else "The details could not be written to a file.")


def install(where: str = "") -> None:
    """Every uncaught error of the program, and of its worker threads, written to a crash file (Ctrl-C is no crash).
    The usual ending (the traceback in the terminal) still happens. Installing twice keeps one hook."""
    _INSTALLED["where"] = where or _INSTALLED["where"]
    # Each hook on its own: another library (a test runner) may have put back one of them since.
    if getattr(sys.excepthook, "_mme_crashlog", False) is not True:
        previous = sys.excepthook

        def hook(exc_type, exc, tb):
            if not issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
                path, refused = report(exc_type, exc, tb), refusal(exc)
                if refused:  # nothing to read in a traceback: what to do is in the sentence
                    print(f"\nMoukhlijMatExtract stopped: {refused}" + (f"\n(The details: {path})" if path else ""),
                          file=sys.stderr)
                    return
                print(f"\n{_said(path)}", file=sys.stderr)
            previous(exc_type, exc, tb)

        hook._mme_crashlog = True
        hook.__wrapped__ = previous
        sys.excepthook = hook
    if getattr(threading.excepthook, "_mme_crashlog", False) is not True:
        previous_thread = threading.excepthook

        def thread_hook(args):
            if args.exc_type is not None and not issubclass(args.exc_type, (KeyboardInterrupt, SystemExit)):
                path = report(args.exc_type, args.exc_value, args.exc_traceback)
                if args.exc_value is not None and refusal(args.exc_value):
                    logging.error(plainly(args.exc_value))
                    return
                logging.error(_said(path))
            previous_thread(args)

        thread_hook._mme_crashlog = True
        threading.excepthook = thread_hook


def watch(root) -> None:
    """A window's own errors (a button whose action fails) written to a crash file, and said in a message box."""
    from .gui import busy
    busy.install()  # the actions of the windows built from here on are seen by the “Working …” window

    def failed(exc_type, exc, tb):
        path, refused = report(exc_type, exc, tb), refusal(exc)
        if not refused:
            traceback.print_exception(exc_type, exc, tb)
        try:
            from tkinter import messagebox
            from .keysafe import hide_keys
            messagebox.showerror("MoukhlijMatExtract", plainly(exc) if refused else
                                 f"Something went wrong: {exc_type.__name__}: {hide_keys(exc)}\n\n{_said(path)}",
                                 parent=root)
        except Exception:
            pass
    root.report_callback_exception = failed
    _close_on_signals(root)


def _close_on_signals(root) -> None:
    """Ctrl-C in the terminal, closing the terminal (SIGHUP), a request to stop (SIGTERM), or the window closed or
    the program quit (⌘Q): the window closes cleanly, once a step that runs has stopped and saved its work. Tk's own
    handler (macOS) shut Tcl down from whatever thread the signal reached, calling Python from there: Python then
    stopped with a fatal error ("Python quit unexpectedly"). Python runs its signal handlers on the main thread, where
    closing the window is safe."""
    import signal
    from . import runcontrol
    state = {"stopping": False}

    def end_loop() -> None:
        # Only the loop is ended here: Tk may be in the middle of its own work (a resize), and closing the window
        # under it crashed Tk. run() closes the window once the loop has returned.
        try:
            root.quit()
        except Exception:
            pass

    def wait_for_steps() -> None:
        try:
            if runcontrol.busy_steps():
                root.after(200, wait_for_steps)
                return
        except Exception:  # the window is going
            pass
        runcontrol.say_box("done")
        end_loop()

    def stop_steps() -> None:
        from .gui import busy
        # Asked from the terminal, which has the keyboard: the wheel is shown over the window all the same.
        try:
            busy.stopping(root, lambda: bool(runcontrol.busy_steps()), behind=True)
        except Exception:  # a comfort only
            pass
        for _, stop in runcontrol.busy_steps():
            try:
                stop()  # as the Stop button: what is under way is left off, what was finished is saved
            except Exception:
                pass
        wait_for_steps()

    def close(signum, frame) -> None:
        if state["stopping"]:  # a second signal while the steps stop: quit at once
            runcontrol.say_box("quit")
            root._mme_force_exit = True
            end_loop()
            return
        if not runcontrol.busy_steps():  # nothing running: the window closes now
            end_loop()
            return
        # A step runs (a search, a download, an extraction): closing the window under it left its threads working
        # with no window, and the program never ended. It is stopped first, the window kept until it has.
        state["stopping"] = True
        runcontrol.say_box("wait", runcontrol.signal_words(signum))
        try:
            root.after(0, stop_steps)  # from the loop, not from inside whatever Tk was doing
        except Exception:
            end_loop()

    def close_window() -> None:
        # The main window's close button, or Quit (⌘Q): a step that runs — in this window or in a part opened from
        # it — is stopped and its last save waited for, as for a first Ctrl-C. Quitting at once ended the program
        # with the save half done: the papers of the last batch were lost.
        if state["stopping"]:  # already stopping: asked whether to quit at once (the app has no terminal for Ctrl-C)
            if state.get("asking"):
                return
            state["asking"] = True
            try:
                from tkinter import messagebox
                now = messagebox.askyesno(
                    "Quit at once?", "MoukhlijMatExtract is saving what it finished and closes by itself when it is "
                    "done.\n\nQuit at once instead? The save under way is lost (what was saved before is kept).",
                    icon="warning", default="no", parent=root)
            except Exception:
                now = False
            finally:
                state["asking"] = False
            if now and runcontrol.busy_steps():
                runcontrol.say_box("quit")
                root._mme_force_exit = True
                end_loop()
            return
        if not runcontrol.busy_steps():
            end_loop()
            return
        state["stopping"] = True
        runcontrol.say_box("wait", "the window was closed")
        stop_steps()

    close._mme_closes = True
    root._mme_close_window = close_window
    try:
        root.protocol("WM_DELETE_WINDOW", close_window)  # a window built on `root` may put its own in place
        root.createcommand("::tk::mac::Quit", close_window)  # macOS: ⌘Q and “Quit” in the menu and the Dock
    except Exception:
        pass
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        number = getattr(signal, name, None)
        if number is not None:
            try:
                signal.signal(number, close)
            except (ValueError, OSError):  # not the main thread, or a signal this system does not let go of
                pass


def run(root) -> None:
    """The window's loop, then the window closed — outside any of Tk's work — when the loop ended without it (a stop
    signal, see _close_on_signals). Every window of the program runs through it. While it turns, the small “Working …”
    window is shown whenever an action keeps the program busy (gui/busy.py)."""
    from .gui import busy
    busy.start(root)
    try:
        root.mainloop()
    finally:
        busy.stop()
    try:
        if root.winfo_exists():
            root.destroy()
    except Exception:  # already closed
        pass
    if getattr(root, "_mme_force_exit", False):  # “quit at once”: the threads of a step are not waited for
        import os
        import sys
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        finally:
            os._exit(130)
