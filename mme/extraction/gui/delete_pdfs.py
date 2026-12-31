# mme/extraction/gui/delete_pdfs.py
"""“Delete the extracted PDFs…”: after an extraction (the card of the run, the Tracking window), the PDFs whose values
are in the database can be deleted to free the disk, with the copies of them and the damaged PDFs — never the data,
never a failed or not yet extracted PDF (mme/extraction/filestatus.py: `deletable`, `damaged`). They go to the Trash where there is one. A web paper whose PDF is
deleted this way is not downloaded again: it is tracked as extracted.

    offer_deletion(parent, output_dir, input_dir, files=None, on_done=None)

The PDFs are checked (their checksum against papers.csv) and deleted on a working thread; the window never waits."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox
from typing import Callable, List, Optional

from .. import filestatus
from . import busy

BUTTON_TEXT = "Delete the extracted PDFs…"
TITLE = "MoukhlijMatExtract"
_POLL_MS = 100


def size_text(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def _in_background(widget: tk.Misc, work: Callable[[], object], then: Callable[[object], None]) -> None:
    """Runs `work` on a working thread, then `then(result)` on the window's thread (the error, if it raised)."""
    box: List[object] = []

    def run() -> None:
        try:
            box.append(work())
        except Exception as error:  # said in the window, never lost on the thread
            box.append(error)
    thread = threading.Thread(target=run, daemon=True, name="delete-extracted-pdfs")
    thread.start()
    busy.during(widget, thread.is_alive, "Delete the extracted PDFs")

    def poll() -> None:
        try:
            if not widget.winfo_exists():
                return
        except tk.TclError:
            return
        if not box:
            widget.after(_POLL_MS, poll)
            return
        then(box[0])
    widget.after(_POLL_MS, poll)


def question(chosen: List[dict], to_trash: bool, web: bool, leftovers: Optional[List[dict]] = None,
             damaged: Optional[List[dict]] = None) -> str:
    """What the confirmation says: how many, how much room, what is kept, what becomes of them. `leftovers`: the
    download records (.json) that PDFs deleted earlier left in the folder; they go too. `damaged`: the PDFs that cannot
    be read; they go too."""
    leftovers, damaged = leftovers or [], damaged or []
    total = sum(int(item["bytes"]) for item in [*chosen, *damaged]) + sum(int(item["bytes"]) for item in leftovers)
    where = "They are moved to the Trash, so they can be got back." if to_trash else \
        "There is no Trash here: they are deleted for good."
    records = (f"\n\nThe {len(leftovers):,} download record(s) (.json) left by PDFs deleted earlier go too."
               if leftovers else "")
    after = ("the next “3 · Download” looks for a good copy." if web else
             "nothing was read from them; put a good copy in the folder to extract them.")
    broken = ", ".join(str(item["file"]) for item in damaged[:6]) + (" …" if len(damaged) > 6 else "")
    if damaged and not chosen:
        return (f"Delete {len(damaged):,} damaged PDF(s) ({size_text(total)})?\n\n{broken}\n\nThey cannot be read: {after} "
                f"{where}{records}")
    if not chosen:
        return (f"Delete {len(leftovers):,} leftover download record(s) (.json, {size_text(total)})?\n\n"
                "Their PDFs were deleted earlier; what they hold is in the database. " + where)
    names = "\n".join(f"  • {item['file']}" for item in chosen[:6]) + (f"\n  … and {len(chosen) - 6} more"
                                                                         if len(chosen) > 6 else "")
    again = (" They are tracked as extracted: the next download does not get them again." if web else "")
    return (f"Delete {len(chosen):,} extracted PDF(s) ({size_text(total)})?\n\n{names}\n\n"
            f"Their values stay in the database. Each one's download record (.json) goes with it. {where}{again}"
            + (f"\n\n{len(damaged):,} damaged PDF(s) go too ({broken}): {after}" if damaged else "")
            + f"{records}\n\nFailed and not yet extracted PDFs are kept.")


def offer_deletion(parent: tk.Misc, output_dir: str, input_dir: str, files: Optional[List[str]] = None,
                   on_done: Optional[Callable[[dict], None]] = None, web: bool = False,
                   confirm: Callable[..., bool] = messagebox.askyesno,
                   tell: Callable[..., object] = messagebox.showinfo) -> None:
    """Finds the PDFs that can go (`files`: only these file names), asks, deletes them, says what came of it, then
    `on_done(result)`. `web`: the PDFs of a web job (the question says they are not downloaded again)."""
    from .. import outputs

    def found(result: object) -> None:
        if isinstance(result, Exception):
            tell(TITLE, f"The PDFs could not be checked: {result}", parent=parent)
            return
        chosen, damaged, leftovers = result
        if not chosen and not damaged and not leftovers:
            tell(TITLE, "No extracted PDF to delete: every PDF still in the folder failed, is not yet extracted, or was "
                        "deleted already." if files is None else
                        "None of the chosen PDFs can be deleted: only an extracted or a damaged PDF still in the folder "
                        "can.",
                 parent=parent)
            return
        if not confirm(TITLE, question(chosen, outputs.TO_TRASH, web, leftovers, damaged), parent=parent, icon="warning"):
            return
        _in_background(parent, lambda: filestatus.delete_extracted(output_dir, input_dir, chosen=chosen + damaged,
                                                                   leftovers=leftovers), deleted)

    def deleted(result: object) -> None:
        if isinstance(result, Exception):
            tell(TITLE, f"The PDFs could not be deleted: {result}", parent=parent)
            return
        line = (f"{result['deleted']:,} PDF(s) deleted ({size_text(result['bytes'])} freed)"
                + (f", with {result['records']:,} download record(s) (.json)" if result.get("records") else "")
                + (", moved to the Trash." if result["to_trash"] else "."))
        if result["failed"]:
            line += f"\n\n{len(result['failed'])} could not be deleted:\n" + "\n".join(
                f"  • {name}: {why}" for name, why in result["failed"][:5])
        tell(TITLE, line, parent=parent)
        if on_done is not None:
            on_done(result)

    def find() -> tuple:
        leftovers = filestatus.leftover_sidecars(output_dir, input_dir) if files is None else []
        return (filestatus.deletable(output_dir, input_dir, files), filestatus.damaged(output_dir, input_dir, files),
                leftovers)
    _in_background(parent, find, found)
