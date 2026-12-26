# LocalExtraction/safefile.py
"""A file that takes the place of another only once it is on the disk.

Renaming the new file over the old one is not enough when the power goes: the computer may have written the new name
before the content, which leaves an empty file. So the content is sent to the disk first."""

from __future__ import annotations

import os
from typing import Union

PathLike = Union[str, "os.PathLike[str]"]


def put_in_place(part: PathLike, path: PathLike) -> None:
    """`part`, whole and on the disk, becomes `path`."""
    with open(part, "rb+") as file:  # rb+: Windows only sends to the disk a file that is open for writing
        try:
            os.fsync(file.fileno())
        except OSError:
            pass  # a network folder that cannot be asked: as safe as the rename alone
    os.replace(part, path)
