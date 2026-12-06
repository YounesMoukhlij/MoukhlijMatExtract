# LocalExtraction/charts.py
"""Draws the charts of LocalExtraction/stats.py with matplotlib, and saves them.

    figure(chart, dark=False)          a matplotlib Figure (no pyplot: safe on a working thread)
    save(charts, source)               ~/MoukhlijMatExtract/Statistics/PNG/<source>_<chart>_<date>.png (300 dpi)
                                       ~/MoukhlijMatExtract/Statistics/SVG/<source>_<chart>_<date>.svg

The look, the same in every window: the data in one quiet grey, ONE accent on what the title is about, the numbers on
the bars (no ruler behind them), the finding in the title, where the numbers come from in a small line under the
chart. A chart that names its colours (Chart.hue, .colours, .series_colours) is drawn in them instead: a palette of
eight hues told apart by colour-blind readers too, each with a step for the light and one for the dark appearance,
and four state colours (done, to retry, to get by hand, failed). Text stays in the ink colours, never in a bar's.
On screen it follows the light or dark appearance; a saved file is always light (journals print on white)."""

from __future__ import annotations

import math
import re
import textwrap
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from .stats import Chart

DPI = 300
STATISTICS = "Statistics"
FORMATS = (("PNG", ".png"), ("SVG", ".svg"))
THEMES: Dict[str, Dict[str, str]] = {
    "light": {"bg": "#ffffff", "ink": "#1f2328", "muted": "#6b7280", "grey": "#b8bec7", "accent": "#1f4e79",
              "line": "#d5dbe3"},
    "dark": {"bg": "#2a2e35", "ink": "#eef0f2", "muted": "#9ba3ad", "grey": "#5d646e", "accent": "#7fa8e0",
             "line": "#3b414a"},
}
WIDTH = 7.6  # inches: about the width of a page's text column at 300 dpi
# The colours a chart may name: (light, dark). The eight hues in their fixed order (adjacent ones stay apart for
# colour-blind readers, checked under protanopia and deuteranopia), then the state colours, the same in both.
HUES: Dict[str, tuple] = {
    "blue": ("#257de0", "#338ced"), "orange": ("#f47230", "#e76624"), "aqua": ("#00b894", "#00a888"),
    "yellow": ("#f2a600", "#d28e05"), "magenta": ("#ee7fac", "#e24d8b"), "green": ("#008a17", "#0aac23"),
    "violet": ("#6a4ce2", "#9887ef"), "red": ("#ec4647", "#eb6263"),
    "good": ("#0aac23", "#0aac23"), "warning": ("#fbb315", "#fbb315"), "serious": ("#f18a59", "#f18a59"),
    "critical": ("#dc3c3d", "#dc3c3d"),
}
SOFT = 0.55  # a "/soft" step: this much of the hue over the background (the bars beside the accent, a cited value)


def _figure_class():
    from matplotlib.figure import Figure  # imported when first drawn: a window that never draws does not pay for it
    return Figure


def _count(value: float, percent: bool = False) -> str:
    if percent:
        return f"{100 * value:.0f} %"
    return f"{value:,.0f}" if float(value).is_integer() or abs(value) >= 100 else f"{value:,.2f}"


def _mix(colour: str, background: str, amount: float) -> str:
    """`amount` of `colour` laid over `background` (both "#rrggbb")."""
    a, b = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (colour, background))
    return "#" + "".join(f"{round(x * amount + y * (1 - amount)):02x}" for x, y in zip(a, b))


def colour(name: str, t: Dict[str, str], dark: bool = False) -> str:
    """A colour named in a chart: "blue", "blue/soft" (its softer step), "good", "neutral" (the quiet grey) — or
    a "#rrggbb" as it is. An unknown name is the quiet grey."""
    hue, _, step = name.partition("/")
    if hue.startswith("#"):
        value = hue
    elif hue in HUES:
        value = HUES[hue][1 if dark else 0]
    else:
        return t["grey"]
    return _mix(value, t["bg"], SOFT) if step == "soft" else value


def _colours(chart: Chart, t: Dict[str, str], dark: bool) -> List[str]:
    """One colour per bar: the chart's own, its hue (the accent full, the others soft; a funnel stronger at each
    stage), else the quiet grey and the accent."""
    n = len(chart.labels)
    if chart.colours:
        named = [colour(c, t, dark) for c in chart.colours]
        return (named + [t["grey"]] * n)[:n]
    if chart.hue:
        full = colour(chart.hue, t, dark)
        if chart.kind == "funnel":
            return [_mix(full, t["bg"], SOFT + (1 - SOFT) * i / max(n - 1, 1)) for i in range(n)]
        soft = colour(chart.hue + "/soft", t, dark)
        return [full if chart.accent is None or i == chart.accent else soft for i in range(n)]
    return [t["accent"] if i == chart.accent else t["grey"] for i in range(n)]


def _wrapped(labels: Sequence[str], width: int = 14) -> List[str]:
    """Labels under the bars, on two or three short lines when long (never slanted into the note below)."""
    if max((len(l) for l in labels), default=0) <= 12:
        return list(labels)
    return [textwrap.fill(l, width, max_lines=3, placeholder="…") for l in labels]


def _height(chart: Chart) -> float:
    if chart.kind == "donut":
        return max(3.6, 0.3 * len(chart.labels) + 1.4)
    if chart.kind in ("barh", "funnel"):
        return max(3.0, 0.34 * len(chart.labels) + 1.6)
    if chart.kind == "grouped":
        return max(3.2, 0.5 * len(chart.labels) + 1.8)
    return 4.0


def figure(chart: Chart, dark: bool = False, width: float = WIDTH):
    """The chart drawn, as a Figure (light or dark)."""
    t = THEMES["dark" if dark else "light"]
    fig = _figure_class()(figsize=(width, _height(chart)), facecolor=t["bg"])
    ax = fig.add_axes((0.08, 0.16, 0.88, 0.66))
    ax.set_facecolor(t["bg"])
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(t["line"])
    ax.tick_params(colors=t["muted"], labelsize=8.5, length=0)
    colours = _colours(chart, t, dark)

    if not (chart.values or chart.series):
        ax.set_axis_off()
        ax.text(0.5, 0.5, "Nothing to draw yet", ha="center", va="center", color=t["muted"], transform=ax.transAxes)
    elif chart.kind == "bar":
        _bars(ax, chart, colours, t)
    elif chart.kind in ("barh", "funnel"):
        _bars_across(ax, chart, colours, t)
    elif chart.kind == "hist":
        _histogram(ax, chart, t, colour(chart.hue, t, dark) if chart.hue else t["grey"])
    elif chart.kind == "grouped":
        _grouped(ax, chart, t, [colour(c, t, dark) for c in chart.series_colours])
    elif chart.kind == "donut":
        _donut(ax, chart, colours, t)
    elif chart.kind == "line":
        ax.plot(range(len(chart.values)), chart.values, color=colour(chart.hue, t, dark) if chart.hue else t["accent"],
                linewidth=2)
        _x_labels(ax, chart.labels)
        ax.set_ylabel(chart.unit, color=t["muted"], fontsize=8.5)

    title = textwrap.fill(chart.title, 72)  # bold 11.5 pt: about 72 characters across the figure
    fig.text(0.02, 0.97, title, ha="left", va="top", fontsize=11.5, fontweight="bold", color=t["ink"])
    if chart.note:
        fig.text(0.02, 0.02, textwrap.fill(chart.note, 130), ha="left", va="bottom", fontsize=7.5, color=t["muted"])
    _fit(fig, ax, title, chart)
    return fig


def _fit(fig, ax, title: str, chart: Chart) -> None:
    """Room for the title above and the note below, in inches whatever the height."""
    height = fig.get_figheight()
    above = 0.22 if chart.marks or (chart.kind == "grouped" and len(chart.series) > 1) else 0  # lines' labels, legend
    top = 1 - (0.32 + 0.2 * title.count("\n") + above) / height - 0.04
    lines = max((l.count("\n") for l in _wrapped(chart.labels)), default=0) if chart.kind in ("bar", "line") else 0
    bottom = (0.62 + 0.14 * lines + (0.12 if chart.note and len(chart.note) > 130 else 0)) / height
    if chart.kind == "donut":  # the ring on the left, its legend beside it
        size = max(top - bottom, 0.2)
        ax.set_position((0.03, bottom, min(size * height / fig.get_figwidth(), 0.45), size))
        return
    left = 0.30 if chart.kind in ("barh", "funnel", "grouped") else 0.08
    ax.set_position((left, bottom, 0.95 - left, max(top - bottom, 0.2)))


def _x_labels(ax, labels: Sequence[str]) -> None:
    every = max(1, math.ceil(len(labels) / 18))  # at most ~18 labels under the axis (a run of years)
    shown = _wrapped(labels)
    ax.set_xticks(range(0, len(labels), every))
    ax.set_xticklabels([shown[i] for i in range(0, len(labels), every)], ha="center", linespacing=1.1)


def _donut(ax, chart: Chart, colours: List[str], t: Dict[str, str]) -> None:
    """A ring, a slice per value clockwise from the top; its share written on each slice wide enough, the total and
    the unit in the middle; beside it the legend: each label with its count and share."""
    from matplotlib.patches import Patch
    total = sum(chart.values)
    kept = [(label, value, fill) for label, value, fill in zip(chart.labels, chart.values, colours) if value > 0]
    if not kept:
        return
    labels, values, fills = zip(*kept)
    wedges, _ = ax.pie(values, colors=fills, startangle=90, counterclock=False,
                       wedgeprops={"width": 0.36, "edgecolor": t["bg"], "linewidth": 1.4})
    for wedge, value in zip(wedges, values):
        if value / total >= 0.06:
            angle = math.radians((wedge.theta1 + wedge.theta2) / 2)
            ax.text(0.82 * math.cos(angle), 0.82 * math.sin(angle), f"{100 * value / total:.0f}%", ha="center",
                    va="center", fontsize=8, fontweight="bold", color="#ffffff")
    ax.text(0, 0.08, _count(total), ha="center", va="center", fontsize=15, fontweight="bold", color=t["ink"])
    ax.text(0, -0.2, chart.unit, ha="center", va="center", fontsize=8.5, color=t["muted"])
    ax.set_aspect("equal")
    shares = [f"{100 * v / total:.0f} %" if 100 * v / total >= 1 else "<1 %" for v in values]
    legend = ax.legend([Patch(facecolor=f, edgecolor="none") for f in fills],
                       [f"{label}   {_count(value)} · {share}" for label, value, share in zip(labels, values, shares)],
                       loc="center left", bbox_to_anchor=(1.08, 0.5), frameon=False, fontsize=9, handlelength=1.1,
                       handleheight=1.1, labelspacing=0.55)
    for text in legend.get_texts():
        text.set_color(t["ink"])


def _bars(ax, chart: Chart, colours: List[str], t: Dict[str, str]) -> None:
    xs = range(len(chart.values))
    ax.bar(xs, chart.values, width=0.62, color=colours, edgecolor=t["bg"], linewidth=0.8)
    _x_labels(ax, chart.labels)
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    top = max(chart.values) or 1
    ax.set_ylim(0, top * 1.16)
    if len(chart.values) <= 24:
        for x, v in zip(xs, chart.values):
            ax.text(x, v + top * 0.015, _count(v, chart.percent), ha="center", va="bottom", fontsize=8.5,
                    color=t["ink"])
    else:  # too many bars to number: a scale says how tall they are, with faint lines across to read it by
        _scale(ax, "y", top, chart.percent, t)
        if chart.unit:
            ax.set_ylabel(chart.unit, color=t["muted"], fontsize=8.5)


def _scale(ax, axis: str, top: float, percent: bool, t: Dict[str, str]) -> None:
    """A few round numbers along `axis`, and a hairline across the plot at each."""
    from matplotlib.ticker import FuncFormatter, MaxNLocator
    scale = ax.yaxis if axis == "y" else ax.xaxis
    scale.set_major_locator(MaxNLocator(nbins=5, integer=top >= 5 and not percent))
    scale.set_major_formatter(FuncFormatter(lambda v, _: _count(v, percent) if v else "0"))
    ax.grid(axis=axis, color=t["line"], linewidth=0.6)
    ax.set_axisbelow(True)


def _bars_across(ax, chart: Chart, colours: List[str], t: Dict[str, str]) -> None:
    """Horizontal bars, the first label on top; a funnel adds the share each stage keeps of the one before."""
    n = len(chart.values)
    ys = list(range(n))[::-1]
    ax.barh(ys, chart.values, height=0.62, color=colours, edgecolor=t["bg"], linewidth=0.8)
    ax.set_yticks(ys)
    ax.set_yticklabels([textwrap.shorten(l, 40, placeholder="…") for l in chart.labels], fontsize=8.5, color=t["ink"])
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    top = max(chart.values) or 1
    ax.set_xlim(0, top * (1.42 if chart.kind == "funnel" else 1.18))
    for i, (y, v) in enumerate(zip(ys, chart.values)):
        text = _count(v, chart.percent)
        if chart.kind == "funnel" and i:
            before = chart.values[i - 1]
            text += f"   {100 * v / before:.1f} % of the stage above" if before else ""
        ax.text(v + top * 0.012, y, text, va="center", ha="left", fontsize=8.5, color=t["ink"])
    if chart.unit:
        ax.set_xlabel(chart.unit, color=t["muted"], fontsize=8.5)


def _histogram(ax, chart: Chart, t: Dict[str, str], fill: str) -> None:
    samples = [math.log10(v) for v in chart.values if v > 0] if chart.log10 else list(chart.values)
    if not samples:
        return
    width = chart.bin_width or (max(samples) - min(samples)) / 20 or 1
    low, high = math.floor(min(samples) / width) * width, math.ceil(max(samples) / width) * width
    edges = [low + i * width for i in range(int(round((high - low) / width)) + 1)] or [low, low + width]
    if len(edges) < 2:
        edges = [low, low + width]
    ax.hist(samples, bins=edges, color=fill, edgecolor=t["bg"], linewidth=0.8)
    ax.set_xlabel(chart.unit, color=t["muted"], fontsize=8.5)
    ax.set_ylabel("values", color=t["muted"], fontsize=8.5)
    ax.grid(axis="y", color=t["line"], linewidth=0.6)
    ax.set_axisbelow(True)
    if chart.log10:  # the axis says 10⁻⁴, not −4: the reader sees the value, not its logarithm
        from matplotlib.ticker import FuncFormatter, MaxNLocator
        ax.xaxis.set_major_locator(MaxNLocator(nbins=8, integer=True))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"$10^{{{int(round(v))}}}$"))
    shown = [(value, label) for value, label in chart.marks if low <= value <= high]
    for n, (value, label) in enumerate(shown):
        ax.axvline(value, color=t["muted"], linewidth=0.9, linestyle=(0, (4, 3)))
        # Above the plot, never over the bars or a line; close lines take turns at two heights.
        ax.text(value, 1.02 + 0.07 * (n % 2), label, transform=ax.get_xaxis_transform(), ha="center", va="bottom",
                fontsize=7.5, color=t["muted"], clip_on=False)


def _grouped(ax, chart: Chart, t: Dict[str, str], named: Sequence[str] = ()) -> None:
    """Several series per label, side by side, across (the first label on top); the legend above the plot, in the
    order the bars of a label are drawn."""
    names = list(chart.series)
    n, k = len(chart.labels), max(len(names), 1)
    band = 0.8 / k
    if len(named) >= k:
        shades, alphas = list(named), [1.0] * k
    else:
        shades = [t["grey"], t["accent"]] if k == 2 else [t["accent"]] * k
        alphas = [1.0, 1.0] if k == 2 else [0.35 + 0.65 * i / max(k - 1, 1) for i in range(k)]
    top = max((v for vs in chart.series.values() for v in vs), default=1) or 1
    for j, name in enumerate(names):
        ys = [(n - 1 - i) + 0.4 - band * (j + 0.5) for i in range(n)]
        values = chart.series[name]
        ax.barh(ys, values, height=band * 0.92, color=shades[j], alpha=alphas[j], label=name, edgecolor=t["bg"])
        for y, v in zip(ys, values):
            ax.text(v + top * 0.01, y, _count(v, chart.percent), va="center", fontsize=7.5, color=t["ink"])
    ax.set_yticks(range(n))
    ax.set_yticklabels([textwrap.shorten(l, 40, placeholder="…") for l in chart.labels[::-1]], fontsize=8.5,
                       color=t["ink"])
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    ax.set_xlim(0, top * 1.2)
    if k > 1:
        legend = ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=k, fontsize=8, frameon=False,
                           borderaxespad=0.2, handlelength=1.2, columnspacing=1.6)
        for text in legend.get_texts():
            text.set_color(t["muted"])
    if chart.unit:
        ax.set_xlabel(chart.unit, color=t["muted"], fontsize=8.5)


def png(chart: Chart, dark: bool = False, width: float = WIDTH, dpi: int = 100) -> bytes:
    """The chart drawn as a PNG (`width` inches at `dpi`): a still picture for a window to show."""
    from io import BytesIO
    fig = figure(chart, dark=dark, width=width)
    try:
        out = BytesIO()
        fig.savefig(out, format="png", dpi=dpi, facecolor=fig.get_facecolor())
        return out.getvalue()
    finally:
        fig.clear()


# ---------------------------------------------------------------------------------------------------- saving
def slug(text: str) -> str:
    """A part of a file name: "Web scraping · garnet_nasicon" → "web-scraping-garnet_nasicon"."""
    text = re.sub(r"[^a-z0-9_-]+", "-", str(text).lower()).strip("-")
    return text or "statistics"


def folder(home: Optional[Path] = None) -> Path:
    """~/MoukhlijMatExtract/Statistics (its PNG/ and SVG/ folders hold the saved charts)."""
    if home is None:
        from .about import PROJECT_HOME
        home = PROJECT_HOME
    return Path(home) / STATISTICS


def save(charts: Sequence[Chart], source: str, home: Optional[Path] = None,
         when: Optional[datetime] = None) -> List[Path]:
    """Every chart as a 300 dpi PNG in Statistics/PNG/ and as an SVG in Statistics/SVG/, named
    <source>_<chart>_<date and time>; returns the files written. Light, whatever the screen's appearance."""
    stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H%M")
    root = folder(home)
    written: List[Path] = []
    for kind, suffix in FORMATS:
        (root / kind).mkdir(parents=True, exist_ok=True)
    for chart in charts:
        fig = figure(chart, dark=False)
        try:
            for kind, suffix in FORMATS:
                path = root / kind / f"{slug(source)}_{slug(chart.key)}_{stamp}{suffix}"
                fig.savefig(path, dpi=DPI if suffix == ".png" else None, facecolor=fig.get_facecolor())
                written.append(path)
        finally:
            fig.clear()
    return written
