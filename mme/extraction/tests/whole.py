# mme/extraction/tests/whole.py
"""What a window does not show whole: for the tests of the windows on a small screen."""

from typing import Iterator, List, Tuple

_BUTTONS = ("TButton", "Button", "TMenubutton", "Menubutton", "TCheckbutton", "Checkbutton", "TRadiobutton", "Radiobutton")
_FIELDS = ("TCombobox", "TEntry", "Entry", "TSpinbox", "Spinbox")
_FIELD_WIDTH = 60  # a field narrower than it asks for still serves


def _inside(widget) -> Iterator:
    yield widget
    for child in widget.winfo_children():
        if child.winfo_class() != "Toplevel":
            yield from _inside(child)


def _seen(widget, window) -> Tuple[int, int]:
    """The width and the height of the widget that its window shows. What is above or below in an area that scrolls is
    for its scroll bar: there, only the width counts."""
    left, top = widget.winfo_rootx(), widget.winfo_rooty()
    right, bottom = left + widget.winfo_width(), top + widget.winfo_height()
    scrolled, around = False, widget
    while around is not window:
        around = around.master
        left, right = max(left, around.winfo_rootx()), min(right, around.winfo_rootx() + around.winfo_width())
        scrolled = scrolled or around.winfo_class() == "Canvas"
        if not scrolled:
            top, bottom = max(top, around.winfo_rooty()), min(bottom, around.winfo_rooty() + around.winfo_height())
    return right - left, bottom - top


def not_whole(window) -> List[str]:
    """The buttons, boxes and fields of a window, as it is drawn now, that are cut, or not shown at all for want of
    room, each with what is seen of it."""
    found = []
    for widget in _inside(window):
        kind = widget.winfo_class()
        if kind not in _BUTTONS + _FIELDS:
            continue
        name = f"{kind} “{widget.cget('text')}”" if kind in _BUTTONS else str(widget)
        if not widget.winfo_viewable():
            if widget.winfo_manager() in ("pack", "grid") and widget.master.winfo_viewable():  # (not in another tab)
                found.append(f"{name}: not shown")
            continue
        wide, high = widget.winfo_reqwidth(), widget.winfo_reqheight()
        if kind in _FIELDS:
            wide = min(wide, _FIELD_WIDTH)
        seen_wide, seen_high = _seen(widget, window)
        if seen_wide < wide - 2 or seen_high < high - 2:
            found.append(f"{name}: {seen_wide}×{seen_high} seen of {wide}×{high}")
    return found
