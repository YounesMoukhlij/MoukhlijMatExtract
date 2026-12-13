"""A computer with no screen, as the Linux runners of GitHub are: loaded with `-p LocalExtraction.tests.no_screen`
(core/ on PYTHONPATH), every Tk window fails to open as it does there, before conftest.py is read.

    PYTHONPATH=core python -m pytest -p LocalExtraction.tests.no_screen

test_no_screen.py runs the tests this way, so what only a computer without a screen shows is seen on any computer."""

import tkinter

NO_SCREEN = "no display name and no $DISPLAY environment variable"


def _no_window(self, *args, **kwargs):
    raise tkinter.TclError(NO_SCREEN)


tkinter.Tk.__init__ = _no_window
