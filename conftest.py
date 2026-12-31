"""The tests run with a home folder of their own, so a command they start never makes or writes the
real ~/MoukhlijMatExtract; and every test gets back the working folder a command moved it out of."""

import gc
import os
import shutil
import socket
import sys
import tempfile

import pytest

# The package mme/ is importable even before `pip install -e .` has run again.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

try:
    import tkinter
except ImportError:  # a Python built without Tk: the tests of the windows cannot run, the others do
    collect_ignore = ["mme/extraction/tests/test_browser.py", "mme/extraction/tests/test_result_card.py",
                      "mme/ranking/tests/test_gui.py", "mme/classification/tests/test_window.py"]


def _destroyed_once_settled():
    """A test's window finishes Tk's pending work before it is destroyed, as a window of the program does by running
    its loop. A window destroyed the moment it was made left Tk 9 a "show it" step for a window gone: the next window
    of the run crashed Python (macOS: "Python quit unexpectedly")."""
    try:
        destroy = tkinter.Tk.destroy
    except NameError:  # no Tk
        return

    def settled_destroy(self):
        try:
            self.update_idletasks()
        except tkinter.TclError:
            pass
        destroy(self)
        _live_roots.discard(self)
        _default_root_kept()
    tkinter.Tk.destroy = settled_destroy

    made = tkinter.Tk.__init__

    def counted(self, *args, **kwargs):
        made(self, *args, **kwargs)
        _live_roots.add(self)
    tkinter.Tk.__init__ = counted


import weakref  # noqa: E402

_live_roots: "weakref.WeakSet" = weakref.WeakSet()  # the Tk windows of the tests not destroyed yet


def _default_root_kept():
    """The program makes one Tk window per process, so a Tk variable made without its window (tk.StringVar(value=…))
    belongs to that one. The tests make several, one per test: when the first is destroyed, Tk forgets its default
    window although others are open, and such a variable fails ("Too early to create variable: no default root
    window") — in whichever test comes next, depending on the order. A window still open becomes the default again."""
    if getattr(tkinter, "_default_root", None) is None:
        for root in list(_live_roots):
            try:
                if root.winfo_exists():
                    tkinter._default_root = root
                    return
            except tkinter.TclError:
                continue


def _no_internet():
    """No test asks a real website: its answer, and how long it takes, would decide whether the test passes (a test
    download asked Europe PMC about its made-up papers). A name that is not this computer's is not found, as without a
    connection; the servers some tests start on this computer are reached as usual."""
    look_up = socket.getaddrinfo

    def local_only(host, *args, **kwargs):
        name = host.decode() if isinstance(host, bytes) else host
        if name in (None, "", "localhost", "127.0.0.1", "0.0.0.0", "::1", "::"):
            return look_up(host, *args, **kwargs)
        raise socket.gaierror(socket.EAI_NONAME, f"the tests do not use the internet ({name})")
    socket.getaddrinfo = local_only


def pytest_configure(config):
    _no_internet()
    # The home folder first, before any module of the program is imported: the main folder's path is fixed when
    # mme.extraction.about is first imported.
    config.mme_home = tempfile.mkdtemp(prefix="mme-home-")
    # Matplotlib keeps its font list in the home folder: the real one's, so it is not built again (20 s) every run.
    real_cache = os.path.join(os.path.expanduser("~"), ".matplotlib")
    if "MPLCONFIGDIR" not in os.environ and os.path.isdir(real_cache):
        os.environ["MPLCONFIGDIR"] = real_cache
    os.environ["HOME"] = os.environ["USERPROFILE"] = config.mme_home  # Path.home() on POSIX / Windows
    os.environ["MME_NO_NET_WAIT"] = "1"  # a test's failed request fails: it never waits for the internet
    os.environ["MME_SKIP_KEY_CHECK"] = "1"  # no check of the API keys at a command's start (its own tests turn it on)
    from mme.extraction import about
    if not str(about.PROJECT_HOME).startswith(config.mme_home):  # never a person's own ~/MoukhlijMatExtract
        raise pytest.UsageError(f"the tests would work in {about.PROJECT_HOME}, a person's own folder: "
                                "mme.extraction.about was imported before conftest set the home folder")
    _destroyed_once_settled()
    # The keys of an earlier version (inside the package) are never read by a test: they are a person's own.
    from mme.web.averageScrap import job
    job.OLD_ENV_PATH = os.path.join(tempfile.mkdtemp(prefix="mme-no-keys-"), ".env")
    if not job.ENV_PATH.startswith(config.mme_home):
        raise pytest.UsageError(f"the tests would read the keys of {job.ENV_PATH}, a person's own")


def pytest_unconfigure(config):
    shutil.rmtree(config.mme_home, ignore_errors=True)


@pytest.fixture(autouse=True)
def _windows_freed_on_the_main_thread():
    """The windows of the tests before are freed here, on the main thread. Left to the garbage collector,
    one could be freed by a working thread of a later test (a step loading the extraction, say) — and
    Tk aborts the whole process when its interpreter is freed by a thread other than its own."""
    gc.collect()
    yield
    gc.collect()


@pytest.fixture(autouse=True)
def _same_working_folder():
    folder = os.getcwd()
    yield
    os.chdir(folder)


@pytest.fixture(autouse=True)
def _no_setting_of_another_test():
    """Each test opens the windows as shipped: the settings a test before left in them (gui/remember.py) are gone."""
    shutil.rmtree(os.path.join(os.path.expanduser("~"), ".moukhlijmatextract", "windows"), ignore_errors=True)
    yield


@pytest.fixture(autouse=True)
def _no_real_dialog(monkeypatch):
    """A test never waits on a real message box or file dialog, which no one is there to answer: one it opens without
    stubbing fails at once, saying which (a test that expects one patches it, as before)."""
    try:
        from tkinter import filedialog, messagebox, simpledialog
    except ImportError:  # no Tk
        yield
        return

    def refused(kind):
        def dialog(*args, **kwargs):
            said = [str(a) for a in args[:2]] + [str(kwargs.get(k)) for k in ("title", "message") if kwargs.get(k)]
            raise AssertionError(f"the test opened a real {kind} ({' / '.join(said)[:200]}): patch it in the test")
        return dialog
    for name in ("showinfo", "showwarning", "showerror", "askyesno", "askokcancel", "askyesnocancel", "askquestion",
                 "askretrycancel"):
        monkeypatch.setattr(messagebox, name, refused(f"message box ({name})"))
    for name in ("askstring", "askinteger", "askfloat"):
        monkeypatch.setattr(simpledialog, name, refused(f"question ({name})"))
    for name in ("askopenfilename", "asksaveasfilename", "askdirectory", "askopenfilenames"):
        monkeypatch.setattr(filedialog, name, refused(f"file dialog ({name})"))
    yield


if os.name == "nt":  # Windows: a window drawn fully transparent is skipped by “what is under this point?”
    try:
        import tkinter as _tk

        _attributes = _tk.Wm.wm_attributes

        def _seen_by_windows(self, *args, **kwargs):
            """The tests draw their windows unseen (-alpha 0.0); Windows does not hit-test a window that transparent,
            so the checks of what is in view would find nothing. 2 % opaque: still not seen, but hit-tested."""
            args = list(args)
            for index in range(len(args) - 1):
                if args[index] == "-alpha" and float(args[index + 1]) == 0.0:
                    args[index + 1] = 0.02
            if kwargs.get("alpha") == 0.0:
                kwargs["alpha"] = 0.02
            return _attributes(self, *args, **kwargs)

        _tk.Wm.wm_attributes = _tk.Wm.attributes = _seen_by_windows

        _tk_init = _tk.Tk.__init__

        def _tk_started(self, *args, **kwargs):
            """On the Windows runners of GitHub, starting Tk now and then fails with "Can't find a usable init.tcl"
            (or tk.tcl), "couldn't read file …/auto.tcl", or "invalid command name "tcl_findLibrary"" (what auto.tcl
            defines), although the files are there — a different test each time, one in about a thousand windows.
            That failure, and only that one, is tried again (three times, a moment apart): any other error is raised."""
            import time
            for attempt in range(3):
                try:
                    return _tk_init(self, *args, **kwargs)
                except _tk.TclError as error:
                    not_read = "Can't find a usable" in str(error) or "tcl_findLibrary" in str(error) or (
                        "couldn't read file" in str(error) and ".tcl" in str(error))
                    if not not_read or attempt == 2:
                        raise
                    time.sleep(0.5)

        _tk.Tk.__init__ = _tk_started
    except ImportError:
        pass


try:  # a computer with no screen (the Linux runners of GitHub): a test that opens a window is skipped, never failed
    import tkinter as _tkinter

    _tk_made = _tkinter.Tk.__init__

    def _tk_or_skip(self, *args, **kwargs):
        """Every test of a window says @skipUnless(has_screen()); one that forgets it would fail where there is no
        screen ("no display name and no $DISPLAY"). That failure, and only that one, skips the test instead: any
        other error of Tk is raised as before. Only inside a test: has_screen() itself makes a window while the test
        files are read, and must get the TclError it waits for (a skip there stops the whole run)."""
        try:
            return _tk_made(self, *args, **kwargs)
        except _tkinter.TclError as error:
            no_screen = "no display name" in str(error) or "couldn't connect to display" in str(error)
            if no_screen and _a_test_runs:
                pytest.skip(f"the window needs a screen ({error})")
            raise

    _tkinter.Tk.__init__ = _tk_or_skip
except ImportError:
    pass

_a_test_runs = False  # True from the start of a test's setup to the end of its teardown


@pytest.hookimpl(wrapper=True)
def pytest_runtest_protocol(item, nextitem):
    global _a_test_runs
    _a_test_runs = True
    try:
        return (yield)
    finally:
        _a_test_runs = False
