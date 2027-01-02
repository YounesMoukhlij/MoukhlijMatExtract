# mme/extraction/tests/test_layout.py
"""Windows that fit the screen they open on, and areas a person resizes by dragging the line between them."""

import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from mme.extraction.tests.test_gui import has_screen, tk
from mme.extraction.tests.whole import not_whole
from tkinter import ttk


def screen(width, height):
    return mock.patch.multiple(tk.Misc, winfo_screenwidth=lambda self: width, winfo_screenheight=lambda self: height)


@unittest.skipUnless(has_screen(), "the window needs a screen")
class CompleteTests(unittest.TestCase):
    """A window is seen once all of it is there: not as an empty box that fills up."""

    def setUp(self):
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.addCleanup(self.root.destroy)
        self.window = tk.Toplevel(self.root)
        self.window.attributes("-alpha", 0.0)

    def test_it_is_out_of_sight_while_it_is_built(self):
        from mme.extraction.gui import layout
        with layout.complete(self.window) as window:
            self.assertIs(window, self.window)
            label = ttk.Label(window, text="all of it")
            label.pack()
            self.root.update()
            self.assertEqual(window.state(), "withdrawn")
        self.assertEqual(window.state(), "normal")
        self.assertGreater(window.winfo_reqwidth(), 1)  # as large as what it holds, from the moment it is shown
        self.root.update()
        self.assertEqual(label.winfo_width(), label.winfo_reqwidth())

    def test_one_that_could_not_be_built_is_not_left_out_of_sight(self):
        from mme.extraction.gui import layout
        with self.assertRaises(ValueError), layout.complete(self.window):
            raise ValueError("the error is said, and the window can be closed")
        self.assertEqual(self.window.state(), "normal")


@unittest.skipUnless(has_screen(), "the window needs a screen")
class PlaceTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.addCleanup(self.root.destroy)

    def placed(self, width, height, size, minsize):
        from mme.extraction.gui import layout
        asked = []  # the geometry asked for (this computer's own screen would pull it back onto itself)
        with screen(width, height), mock.patch.object(self.root, "geometry", side_effect=asked.append):
            layout.place(self.root, size, minsize)
            usable = layout.usable(self.root)
        geometry = asked[-1]
        w, rest = geometry.split("x")
        h, x, y = rest.split("+")
        return (int(w), int(h), int(x), int(y)), self.root.minsize(), usable

    def test_a_small_laptop_gets_a_window_within_its_screen_and_a_minimum_it_can_hold(self):
        (w, h, x, y), (mw, mh), (uw, uh) = self.placed(1280, 720, (1280, 860), (960, 760))
        self.assertLessEqual((w, h), (uw, uh))
        self.assertLessEqual(w, uw)
        self.assertLessEqual(h, uh)
        self.assertLessEqual(mh, h)
        self.assertLessEqual(mw, w)
        self.assertGreaterEqual(x, 0)
        self.assertGreaterEqual(y, 0)

    def test_a_large_screen_gets_a_larger_window_centred(self):
        (w, h, x, y), _, (uw, uh) = self.placed(2560, 1440, (1260, 820), (1000, 640))
        self.assertGreater(w, 1260)
        self.assertGreater(h, 820)
        self.assertLessEqual(w, uw)
        self.assertLessEqual(abs((2560 - w) // 2 - x), 2)  # centred across

    def test_a_window_is_wider_where_the_text_is(self):
        from mme.extraction.gui import layout
        with screen(1600, 1000):
            for wide, width in ((1.0, 1000), (1.2, 1200)):
                with mock.patch.object(layout, "text_factor", return_value=wide):
                    self.assertEqual(layout.fitted(self.root, (1000, 700)), (width, 700))
        self.assertTrue(1.0 <= layout.text_factor(self.root) <= layout.WIDER)

    def test_the_footer_never_stops_in_the_middle_of_a_word(self):
        from mme.extraction.gui import design
        design.footer(self.root).pack(fill="x")
        words = self.root.winfo_children()[-1].words
        whole = design._that_fits("one · two · three", words, 5000)
        self.assertEqual(whole, "one · two · three")
        self.assertEqual(design._that_fits("one · two · three", words, 1), "one")
        for width in (1600, 900, 700):
            self.root.geometry(f"{width}x80")
            self.root.update()
            shown = words.cget("text")
            self.assertTrue(shown.startswith("MoukhlijMatExtract"))
            self.assertTrue(design.PROMISE.endswith(shown.split(" · ")[-1]) or f"{shown.split(' · ')[-1]} · " in
                            f"{shown.split(' · ')[0]} · GNU AGPL-3.0-or-later · {design.PROMISE}", shown)

    def test_a_dialog_opens_over_the_window_it_belongs_to(self):
        from mme.extraction.gui import layout
        self.root.geometry("800x600+300+200")
        self.root.update()
        dialog = tk.Toplevel(self.root)
        layout.place(dialog, (400, 300), parent=self.root)
        dialog.update_idletasks()
        size, x, y = dialog.geometry().split("+")
        width, x, y = int(size.split("x")[0]), int(x), int(y)
        self.assertLessEqual(abs(x + width // 2 - (self.root.winfo_rootx() + 400)), 40)  # their middles
        # (a third of the way down, 50 above the middle; the title bar of Windows or Linux comes on top of it)
        self.assertLessEqual(abs(y - (self.root.winfo_rooty() + 150)), 100)


    def test_a_dialog_without_a_size_opens_over_its_window_too(self):
        from mme.extraction.gui.dialogs import Dialog
        self.root.geometry("800x600+300+200")
        self.root.update()
        dialog = Dialog(self.root, "A question")
        ttk.Label(dialog.body, text="A few words").pack()
        dialog.update()
        middle = dialog.winfo_rootx() + dialog.winfo_width() // 2
        self.assertLessEqual(abs(middle - (self.root.winfo_rootx() + 400)), 40)

    def test_a_dialog_asked_before_its_window_is_drawn_waits_for_it(self):
        from mme.extraction.gui import layout
        self.root.withdraw()
        self.root.update()
        dialog = tk.Toplevel(self.root)
        with mock.patch.object(dialog, "geometry") as placed:
            layout.over(dialog, self.root)
            self.root.update()
            placed.assert_not_called()
            self.root.deiconify()
            for _ in range(40):
                self.root.update()
                self.root.after(25)
                if placed.called:
                    break
            placed.assert_called_once()


@unittest.skipUnless(has_screen(), "the window needs a screen")
class HeadingTests(unittest.TestCase):
    def test_no_column_title_is_cut(self):
        from tkinter import font
        from mme.extraction.gui import theme
        root = tk.Tk()
        self.addCleanup(root.destroy)
        theme.apply(root)
        tree = ttk.Treeview(root, columns=("papers", "checks"), show="headings")
        tree.heading("papers", text="papers that state it")
        tree.column("papers", width=20, stretch=False)
        tree.heading("checks", text="checks")
        tree.column("checks", width=600)
        tree.pack()
        root.update()
        title = font.Font(root=root, font=ttk.Style(root).lookup("Treeview.Heading", "font"))
        self.assertGreater(int(tree.column("papers", "width")), title.measure("papers that state it"))
        self.assertLess(int(tree.column("checks", "width")), 600)  # the room comes from the column that stretches
        line = font.nametofont("TkDefaultFont", root=root).metrics("linespace")
        self.assertGreater(int(ttk.Style(root).lookup("Treeview", "rowheight")), line)


def seen(widget) -> bool:
    """What is drawn at the middle of the widget is the widget (or a part of it): it is in view, not merely mapped."""
    x = widget.winfo_rootx() + widget.winfo_width() // 2
    y = widget.winfo_rooty() + widget.winfo_height() // 2
    found = widget.winfo_containing(x, y)
    return found is not None and str(found).startswith(str(widget))


@unittest.skipUnless(has_screen(), "the window needs a screen")
class RowTests(unittest.TestCase):
    """layout.wraps and layout.shares: what does not fit side by side goes on a line under it, and two lists share a height."""

    def setUp(self):
        self.root = tk.Tk()
        self.root.attributes("-alpha", 0.0)
        self.addCleanup(self.root.destroy)

    def at(self, size: str) -> None:
        self.root.geometry(size)
        end = time.time() + 0.3
        while time.time() < end:
            self.root.update()
            time.sleep(0.01)

    def test_the_buttons_a_row_is_too_narrow_for_go_under_it_and_come_back(self):
        from mme.extraction.gui import layout
        row = ttk.Frame(self.root, padding=(12, 8))
        row.pack(fill="x")
        buttons = [ttk.Button(row, text=text) for text in ("About & methods", "API keys…", "Coverage…", "Statistics…", "Tracking…", "Summary…")]
        for index, button in enumerate(buttons):
            button.pack(side="right" if index else "left", padx=(6, 0))
        layout.wraps(row)

        def lines() -> int:
            self.assertEqual(not_whole(self.root), [])
            return len({button.winfo_rooty() for button in buttons if button.winfo_ismapped()})
        wide = sum(button.winfo_reqwidth() + 6 for button in buttons) + 24
        self.at(f"{wide + 20}x300")
        self.assertEqual(lines(), 1)
        self.assertGreater(buttons[1].winfo_rootx(), buttons[2].winfo_rootx())  # still packed from the right
        self.at(f"{wide - 40}x300")
        self.assertEqual(lines(), 2)
        self.at(f"{wide // 3}x300")
        self.assertGreaterEqual(lines(), 3)
        self.at(f"{wide - 40}x300")
        buttons[3].pack_forget()  # one the window hides: the others fit again
        self.at(f"{wide - 40}x301")
        self.assertEqual(lines(), 1)
        self.assertFalse(buttons[3].winfo_ismapped())
        buttons[1].configure(text="API keys… (2 refused, look at them)")  # one that grew
        self.at(f"{wide - 40}x300")
        self.assertEqual(lines(), 2)

    def test_the_smallest_window_is_wide_enough_for_a_row_that_is_on_two_lines_already(self):
        from mme.extraction.gui import layout
        row = ttk.Frame(self.root)
        row.pack(fill="x")
        for number in range(5):
            ttk.Button(row, text=f"Button {number}").pack(side="left", padx=(6, 0))
        layout.wraps(row)
        self.at("900x200")
        wide = row.one_line()
        self.assertAlmostEqual(wide, sum(button.winfo_reqwidth() + 6 for button in row.winfo_children()
                                         if button.winfo_class() == "TButton"), delta=1)
        self.at(f"{wide - 50}x200")
        self.assertLess(row.winfo_reqwidth(), wide)  # two lines
        with mock.patch.object(layout, "usable", return_value=(1500, 900)):
            layout.holds(self.root, row, around=30)
        self.assertEqual(self.root.minsize()[0], wide + 30)

    def test_a_row_is_looked_at_once_for_all_its_buttons(self):
        """Each look asks Tk some twenty things: made for each event of each button, they kept the window from answering
        for seconds while a thread read a large database."""
        from mme.extraction.gui import layout
        row = ttk.Frame(self.root)
        row.pack(fill="x")
        for number in range(12):
            ttk.Button(row, text=f"Button {number}").pack(side="left")
        layout.wraps(row)
        looks = []
        inner = row.pack_slaves
        row.pack_slaves = lambda: looks.append(1) or inner()
        self.at("2000x300")
        self.assertLessEqual(len(looks), 4)
        self.assertGreaterEqual(len(looks), 1)

    def test_a_row_in_a_window_as_large_as_what_it_holds_settles(self):
        """The result of a second step, in the window that shows the first: two lines of buttons made it narrower and one
        line wider, each calling for the other without end. The program froze, and macOS closed it. In a process of its
        own, which it would take with it."""
        script = (
            "import sys, time, tkinter as tk\n"
            "from tkinter import ttk\n"
            "from mme.extraction.gui import layout\n"
            "root = tk.Tk(); root.attributes('-alpha', 0.0)\n"
            "def wait(seconds, sizes):\n"
            "    end = time.time() + seconds\n"
            "    while time.time() < end: root.update(); time.sleep(0.005)\n"
            "for given in (0, 470):\n"
            "    top = tk.Toplevel(root); top.attributes('-alpha', 0.0); top.resizable(False, False); sizes = []\n"
            "    def seen(event, top=top, sizes=sizes):\n"
            "        if event.widget is top: sizes.append(event.width)\n"
            "        if len(sizes) > 200: print('without end', sizes[:8], flush=True); import os; os._exit(7)\n"
            "    top.bind('<Configure>', seen)\n"
            "    tk.Frame(top, width=500, height=1).pack()\n"
            "    book = ttk.Notebook(top); book.pack(fill='both', expand=True)\n"
            "    book.add(ttk.Label(book, text='the first result'), text='1'); wait(0.3, sizes)\n"
            "    card = ttk.Frame(book); row = ttk.Frame(card); row.pack(fill='x')\n"
            "    for n in range(6): ttk.Button(row, text=f'Button number {n}').pack(side='left', padx=(0, 6))\n"
            "    layout.wraps(row, given)\n"
            "    book.add(card, text='2'); book.select(card); top.deiconify(); top.lift(); wait(0.6, sizes)\n"
            "    buttons = [b for b in row.winfo_children() if b.winfo_class() == 'TButton']\n"
            "    right = max(b.winfo_rootx() + b.winfo_width() for b in buttons) - top.winfo_rootx()\n"
            "    print(given, len({b.winfo_rooty() for b in buttons}), right <= top.winfo_width(), top.winfo_width(), flush=True)\n")
        root = Path(__file__).resolve().parents[3]
        done = subprocess.run([sys.executable, "-c", script], cwd=root, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, (done.stdout + done.stderr)[-800:])
        followed, given = (line.split() for line in done.stdout.splitlines()[:2])
        self.assertEqual((followed[2], given[2]), ("True", "True"), done.stdout)  # no button is cut
        self.assertGreaterEqual(int(given[1]), 2)
        self.assertLess(int(given[3]), 540)  # placed for the width given: the window did not grow

    def test_a_window_follows_what_it_holds_until_a_person_resizes_it(self):
        """The answer of the system, late or another size than asked, was taken for a person's: on Linux the main window stayed
        102 pixels too tall."""
        from mme.extraction.gui import layout
        from mme.extraction.gui.widgets import Scrolled
        window = tk.Toplevel(self.root)
        window.attributes("-alpha", 0.0)
        page = Scrolled(window)
        page.pack(fill="both", expand=True)
        text = ttk.Frame(page.inner, width=400, height=200)
        text.pack()
        layout.place(window, (400, 200), exact=True)
        layout.as_tall_as(window, page.inner, page.inner.winfo_reqheight)

        def has(height, seconds=5.0) -> None:
            end = time.monotonic() + seconds
            while time.monotonic() < end and window.winfo_height() != height:
                self.root.update()
                time.sleep(0.01)
            self.assertEqual(window.winfo_height(), height)
        has(200)
        text.configure(height=260)
        has(260)
        window.geometry("400x251")  # the system gives less than what it was asked
        has(251)
        with mock.patch.object(layout, "ANSWER", 0.0):
            text.configure(height=300)
            has(300)
        window.geometry("400x280")  # a person's
        has(280)
        text.configure(height=340)
        with self.assertRaises(AssertionError):
            has(340, seconds=0.4)
        has(280)

    def test_two_lists_share_a_short_window_until_the_line_is_dragged(self):
        from mme.extraction.gui import layout
        split = ttk.PanedWindow(self.root, orient="vertical")
        split.pack(fill="both", expand=True)
        for weight in (3, 2):
            split.add(ttk.Treeview(split, height=12), weight=weight)
        layout.shares(split, 0.5)
        for height in (200, 600):
            self.at(f"400x{height}")
            self.assertAlmostEqual(split.sashpos(0), height / 2, delta=3)
        split.sashpos(0, 100)
        split.event_generate("<ButtonRelease-1>", x=5, y=100)
        self.at("400x500")
        self.assertLess(split.sashpos(0), 200)


@unittest.skipUnless(has_screen(), "the window needs a screen")
class StackTests(unittest.TestCase):
    def setUp(self):
        from tkinter import ttk
        from mme.extraction.gui import layout
        self.root = tk.Tk()
        self.root.geometry("700x500+40+40")
        self.root.attributes("-alpha", 0.0)  # drawn, as in real use, but not seen
        self.addCleanup(self.root.destroy)
        self.frame = ttk.Frame(self.root)
        self.frame.pack(fill="both", expand=True)
        self.stack = layout.Stack(self.frame)
        self.rows = []
        for n in range(4):
            row = ttk.Button(self.stack.host, text=f"row {n}")
            row.pack(fill="x", pady=4)
            self.rows.append(row)
        self.book = ttk.Notebook(self.frame)
        self.book.add(ttk.Frame(self.book, height=300), text="tab")

    def pump(self):
        for _ in range(20):
            self.root.update()

    def test_the_controls_above_and_the_tabs_below_are_drawn(self):
        self.stack.below(self.book)
        self.pump()
        self.assertTrue(all(seen(row) for row in self.rows))  # in view, not hidden behind another widget
        self.assertTrue(seen(self.book))
        ys = [row.winfo_rooty() for row in self.rows]
        self.assertEqual(ys, sorted(ys))
        self.assertLess(ys[-1], self.book.winfo_rooty())
        self.assertGreater(self.book.winfo_height(), 150)

    def test_a_short_window_keeps_room_for_the_tabs_and_the_controls_scroll(self):
        from tkinter import ttk
        for n in range(20):  # far more controls than the window can show
            ttk.Label(self.stack.host, text=f"more {n}").pack(fill="x")
        self.stack.below(self.book)
        self.pump()
        self.assertGreaterEqual(self.book.winfo_height(), int(0.38 * self.stack.split.winfo_height()))
        self.assertTrue(self.stack.upper.scrolls())  # its bar is there, the rest is a scroll away
        self.assertTrue(seen(self.rows[0]))

    def test_a_card_shown_later_goes_above_the_tabs(self):
        from mme.extraction.gui.result_card import Outcome, ResultCard
        card = ResultCard(self.stack.host)
        self.stack.below(self.book, cards=(card,))
        card.show(Outcome("Done", detail="all went well"), bell=False)
        self.pump()
        self.assertTrue(seen(card))
        self.assertLess(card.winfo_rooty(), self.book.winfo_rooty())



class ScrolledTests(unittest.TestCase):
    @unittest.skipUnless(has_screen(), "the window needs a screen")
    def test_wrapped_text_near_the_edge_settles(self):
        """Text that wraps to the width it has, about as tall as the area: showing the bar made the text narrower and
        taller (the bar stayed), hiding it made the text wider and shorter (the bar went), without end."""
        import os
        import subprocess
        import sys
        script = (
            "import tkinter as tk\n"
            "from mme.extraction.gui.widgets import Scrolled, WrapLabel\n"
            "root = tk.Tk(); root.attributes('-alpha', 0.0)\n"
            "area = Scrolled(root); area.pack(fill='both', expand=True)\n"
            "for n in range(6):\n"
            "    WrapLabel(area.inner, text=' '.join(['a fairly long sentence that wraps'] * 6)).pack(fill='x')\n"
            "for height in range(60, 400, 3):\n"
            "    root.geometry(f'420x{height}')\n"
            "    for _ in range(20): root.update()\n"
            "print('settled')\n")
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))  # the repository
        done = subprocess.run([sys.executable, "-c", script], cwd=root, capture_output=True, text=True, timeout=90)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "settled"), done.stderr[-500:])

    @unittest.skipUnless(has_screen(), "the window needs a screen")
    def test_a_page_not_shown_yet_has_a_width_of_its_own(self):
        """As wide as its texts asked, while they wrap to its width, two of them could call for each other without end: the
        program stood still as the window opened."""
        from mme.extraction.gui.widgets import Scrolled
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        for given, wide in (((), 640), ((900,), 900)):
            window = tk.Toplevel(root)
            window.withdraw()
            page = Scrolled(window, *given)
            page.pack(fill="both", expand=True)
            ttk.Frame(page.inner, width=2000, height=50).pack()  # asks for more
            window.update_idletasks()
            # (1: some systems lay it out only once it is shown)
            self.assertIn(page.inner.winfo_width(), (1, wide - page.gap.winfo_reqwidth()))

    @unittest.skipUnless(has_screen(), "the window needs a screen")
    def test_a_late_resize_while_the_window_closes_is_no_error(self):
        """Closing a window, Tk may still deliver a resize to a scrolling area whose canvas is already gone: it used
        to raise (shown as "Something went wrong" while the window closed)."""
        from mme.extraction.gui.widgets import Scrolled
        root = tk.Tk()
        root.attributes("-alpha", 0.0)
        self.addCleanup(lambda: root.winfo_exists() and root.destroy())
        area = Scrolled(root)
        area.pack(fill="both", expand=True)
        root.update()
        area.canvas.destroy()
        area._resized()                                       # no TclError
        area._canvas_resized(type("Event", (), {"width": 200})())

    @unittest.skipUnless(has_screen(), "the window needs a screen")
    def test_a_window_sized_by_what_it_holds_settles(self):
        """Without a size of its own, a window takes the size its content asks for. The scroll bar of a short frame
        once asked for height, the window grew, the bar went, the window shrank, and so on: the window never settled
        (and Tk's stack ran out: a crash)."""
        import os
        import subprocess
        import sys
        script = (
            "import tkinter as tk\n"
            "from mme.extraction.gui.widgets import Scrolled\n"
            "root = tk.Tk(); root.attributes('-alpha', 0.0)\n"
            "for _ in range(3):\n"
            "    s = Scrolled(root); s.pack(fill='both', expand=True)\n"
            "    tk.Label(s.inner, text='x').pack()\n"
            "for _ in range(50): root.update()\n"
            "print('settled')\n")
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))  # the repository
        done = subprocess.run([sys.executable, "-c", script], cwd=root, capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "settled"), done.stderr[-500:])


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(has_screen(), "the window needs a screen")
class ScrolledWheelTests(unittest.TestCase):
    def test_the_open_list_of_a_combobox_under_the_pointer_does_not_crash_the_wheel(self):
        """A crash once: the wheel over the open list of a combobox (a window Tk makes itself, “….popdown”, with no
        Python widget behind it) raised KeyError: 'popdown'. The list is not the scroll area: the wheel is the list's."""
        from types import SimpleNamespace
        from mme.extraction.gui.widgets import Scrolled
        root = tk.Tk()
        root.attributes("-alpha", 0.0)
        self.addCleanup(root.destroy)
        area = Scrolled(root)
        area.pack()
        box = ttk.Combobox(area.inner)
        box.pack()
        root.update()
        real = area.tk
        for path, inside in ((f"{box}.popdown.f.l", False), (str(box), True), ("", False), (".other", False)):
            area.tk = SimpleNamespace(call=lambda *args, p=path: p)
            try:
                self.assertEqual(area._inside(10, 10), inside, path)
                area._scroll(SimpleNamespace(x_root=10, y_root=10, num=0, delta=-120))  # must not raise
            finally:
                area.tk = real

    def test_many_turns_of_the_wheel_are_shown_in_one_move(self):
        from types import SimpleNamespace
        from mme.extraction.gui.widgets import Scrolled
        root = tk.Tk()
        root.attributes("-alpha", 0.0)
        root.geometry("300x200")
        self.addCleanup(root.destroy)
        area = Scrolled(root)
        area.pack(fill="both", expand=True)
        ttk.Frame(area.inner, height=3000, width=200).pack()
        root.update()
        moves = []
        real = area.canvas.yview_scroll
        area.canvas.yview_scroll = lambda n, what: (moves.append(n), real(n, what))
        area._inside = lambda x, y: True
        for _ in range(12):  # a trackpad: many small turns before the window has time to redraw
            area._scroll(SimpleNamespace(x_root=10, y_root=10, num=0, delta=-1))
        self.assertEqual(moves, [])  # nothing drawn yet
        root.update()
        self.assertEqual(moves, [12])  # one move, as far as all of them
        self.assertGreater(area.canvas.yview()[0], 0)
