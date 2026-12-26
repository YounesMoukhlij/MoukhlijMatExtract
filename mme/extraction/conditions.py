"""The temperature and the pressure of a value: what the paper states, and what is taken when it states nothing.

In the tables, `temperature` and `pressure` hold only what the paper gives (NONE when it gives nothing), and
`assumed_temperature` and `assumed_pressure` the default taken in its place; `basis` says why. A program that needs a
temperature all the same (to tell a room-temperature conductivity, say) asks `condition`, which also says whether the
answer is an assumed one. Tables written before the two columns existed have the default in `temperature` and
`pressure` themselves, with “assumed” in `basis`: both forms are read the same way."""
from __future__ import annotations

import re
from typing import Dict, Mapping, Tuple

CONDITIONS = ("temperature", "pressure")
_BLANK = ("", "none", "nan", "not stated", "not reported")


def _text(value: object) -> str:
    text = str(value if value is not None else "").strip()
    return "" if text.lower() in _BLANK or text.lower().startswith("not recorded") else text


def is_assumed(basis: object, name: str) -> bool:
    """Whether the basis of a value says that this condition is a default (“… | temperature: assumed (…) | …”)."""
    return re.search(rf"(?:^|\|)\s*{name}:\s*assumed", str(basis or "")) is not None


def split(value: object, basis: object, name: str) -> Tuple[str, str]:
    """(stated, assumed) of a condition written in one place: one of the two is NONE."""
    text = _text(value) or "NONE"
    return ("NONE", text) if is_assumed(basis, name) else (text, "NONE")


def condition(row: Mapping[str, object], name: str = "temperature") -> Tuple[str, bool]:
    """The condition a value is taken to hold under, and whether it is assumed: what the paper states, else the
    default. ("", False) when there is neither."""
    text = _text(row.get(name))
    if text:
        return text, is_assumed(row.get("basis"), name)
    text = _text(row.get(f"assumed_{name}"))
    return text, bool(text)


def shown(row: Mapping[str, object], name: str = "temperature") -> str:
    """The condition as a window or a sheet shows it: “298.1 K”, “room temperature (assumed)”, or nothing."""
    text, assumed = condition(row, name)
    return f"{text} (assumed)" if assumed else text


def split_columns(columns: Mapping[str, list], basis: list) -> Dict[str, list]:
    """The four columns of a table that has the stated and the assumed conditions in one (`columns`: name → cells)."""
    result: Dict[str, list] = {}
    for name in CONDITIONS:
        if name in columns:
            pairs = [split(value, why, name) for value, why in zip(columns[name], basis)]
            result[name], result[f"assumed_{name}"] = [p[0] for p in pairs], [p[1] for p in pairs]
    return result
