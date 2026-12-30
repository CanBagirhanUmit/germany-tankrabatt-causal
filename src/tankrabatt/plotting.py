"""Static figures, drawn from the saved result tables.

Every function returns a ``Figure`` and leaves saving to ``save_figure``. Colours follow the
entity across figures: ``clean_10`` is blue and ``clean_strict_6`` orange wherever they appear.
All colour pairs that share a panel stay apart under simulated colour blindness, and line style,
marker shape or a direct label always repeats the distinction.
"""

from __future__ import annotations

from collections.abc import Iterator
from itertools import combinations
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.text import Text

from tankrabatt.config import (
    EU27,
    EVENT_WEEKS,
    RHINE_SPLIT,
    STATUTORY_CUT_EUR_L,
    TREATED,
    TREATMENT_PERIOD,
)
from tankrabatt.panel import assign_week_rel

DPI = 300
PUMP_PRICE = "price_with_tax_eur_l"
FUEL_NAMES = {"petrol_95": "Petrol 95", "diesel": "Diesel"}

INK, MUTED, GRID, SHADE = "#191919", "#5c5c5c", "#e7e7e7", "#f1f1ef"
PLACEBO_GREY = "#b8b8b8"
BLUE, ORANGE, AQUA, RED = "#257de0", "#f47230", "#00b894", "#ec4647"
POOL_COLOURS = {
    "clean_10": BLUE,
    "clean_strict_6": ORANGE,
    "clean_eurozone_7": AQUA,
    "eu_naive_25": INK,
}
POOL_MARKERS = {"clean_10": "o", "clean_strict_6": "s", "clean_eurozone_7": "^"}

STYLE = {
    "font.family": "DejaVu Sans",
    "font.size": 9,
    "text.color": INK,
    "axes.edgecolor": "#c2c2c2",
    "axes.labelcolor": MUTED,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.axisbelow": True,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.7,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "xtick.major.size": 3,
    "ytick.major.size": 0,
    "legend.frameon": False,
    "lines.solid_capstyle": "round",
}

START, END = (pd.Timestamp(d) for d in TREATMENT_PERIOD)
SPIKE = pd.Timestamp("2022-03-14")
EVENT_LAST_CUT_WEEK = 12  # bulletin of 29 August 2022


def _select(table: pd.DataFrame, **filters: str) -> pd.DataFrame:
    keep = np.logical_and.reduce([table[c] == value for c, value in filters.items()])
    if not keep.any():
        raise ValueError(f"No rows for {filters}")
    return table[keep]


def _value(table: pd.DataFrame, column: str, **filters: str) -> float:
    rows = _select(table, **filters)
    if len(rows) != 1:
        raise ValueError(f"Expected one row for {filters}, found {len(rows)}")
    return float(rows[column].iloc[0])


def _week(day: pd.Timestamp) -> float:
    """Position of a calendar day on the ``week_rel`` axis."""
    monday = pd.Series([pd.Timestamp("2022-06-06")])
    return float(assign_week_rel(monday).iloc[0] + (day - monday.iloc[0]).days / 7)


def _headings(fig: Figure, title: str, subtitle: str, note: str) -> None:
    """Title block at the top and footnote at the bottom, at fixed distances in inches."""
    height = fig.get_figheight()
    left = 0.35 / fig.get_figwidth()
    fig.text(left, 1 - 0.22 / height, title, fontsize=14, fontweight="bold", va="top")
    fig.text(left, 1 - 0.54 / height, subtitle, fontsize=9.5, color=MUTED, va="top")
    fig.text(left, 0.15 / height, note, fontsize=7.8, color=MUTED, va="bottom", linespacing=1.4)


def _shade_window(ax: Axes, start: object, end: object) -> None:
    ax.axvspan(start, end, color=SHADE, zorder=0, linewidth=0)
    for edge in (start, end):
        ax.axvline(edge, color=MUTED, linewidth=0.9, zorder=1)


def _reference(ax: Axes, y: float, text: str, x: float) -> None:
    ax.axhline(y, color=MUTED, linewidth=1.2, linestyle=(0, (6, 4)), zorder=2)
    ax.annotate(
        text, (x, y), xytext=(0, -4), textcoords="offset points", va="top", fontsize=8, color=MUTED
    )


# --- Figure 1 -------------------------------------------------------------------------------


def actual_vs_synthetic(scm_series: pd.DataFrame) -> Figure:
    """Germany's pump price and its two synthetic counterparts."""
    with plt.rc_context(STYLE):
        fig, axes = plt.subplots(2, 1, figsize=(10, 8.6), sharex=True)
        fig.subplots_adjust(left=0.075, right=0.975, top=0.835, bottom=0.145, hspace=0.2)
        for ax, (fuel, name) in zip(axes, FUEL_NAMES.items(), strict=True):
            data = _select(scm_series, fuel=fuel, outcome=PUMP_PRICE, variant="demeaned")
            tax_clean = _select(data, pool="clean_10")
            strict = _select(data, pool="clean_strict_6")
            _shade_window(ax, START, END)
            ax.plot(tax_clean["date"], tax_clean["actual"], color=INK, linewidth=2, label="Germany")
            ax.plot(
                tax_clean["date"],
                tax_clean["synthetic"],
                color=BLUE,
                linewidth=1.7,
                linestyle=(0, (5, 2)),
                label="Synthetic Germany, clean_10",
            )
            ax.plot(
                strict["date"],
                strict["synthetic"],
                color=ORANGE,
                linewidth=1.9,
                linestyle=(0, (1, 1.3)),
                label="Synthetic Germany, clean_strict_6",
            )
            ax.set_title(name)
            ax.set_ylabel("Pump price (EUR/L)")
            ax.yaxis.set_major_formatter("{x:.2f}")
            ax.margins(x=0.01, y=0.1)
            for day, side, text in ((START, "right", "1 Jun"), (END, "left", "31 Aug")):
                ax.annotate(
                    text,
                    (day, 0.03),
                    xycoords=("data", "axes fraction"),
                    xytext=(-4 if side == "right" else 4, 0),
                    textcoords="offset points",
                    ha=side,
                    fontsize=8,
                    color=MUTED,
                )
        axes[1].xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 4, 7, 10)))
        axes[1].xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
        fig.legend(
            *axes[0].get_legend_handles_labels(),
            loc="upper left",
            bbox_to_anchor=(0.027, 0.91),
            ncols=3,
            handlelength=3,
        )
        _headings(
            fig,
            "German pump prices fell away from their synthetic counterpart during the tax cut",
            "Weekly consumer prices including taxes. Shaded: Tankrabatt, 1 June to 31 August 2022.",
            "Demeaned synthetic control, weights fitted on 11 Jan 2021 to 30 May 2022. "
            "clean_10: donors without fuel tax changes between February\n"
            "and September 2022. clean_strict_6 also leaves out Austria (Schwechat refinery outage "
            "from 3 June 2022) and Bulgaria, Greece and Romania (non-tax\n"
            "rebates). Austria carries most of the weight in clean_10, so its outage in summer "
            "2022 and its CO2 price from 1 October 2022 push that counterfactual up.\n"
            "Data: European Commission, Weekly Oil Bulletin.",
        )
    return fig


# --- Figure 2 -------------------------------------------------------------------------------


def event_study_and_gap(scm_series: pd.DataFrame, event_study: pd.DataFrame) -> Figure:
    """Weekly gaps from synthetic control and weekly difference-in-differences effects."""
    with plt.rc_context(STYLE):
        fig, axes = plt.subplots(2, 1, figsize=(10, 9), sharex=True)
        fig.subplots_adjust(left=0.08, right=0.975, top=0.84, bottom=0.135, hspace=0.17)
        for ax, (fuel, name) in zip(axes, FUEL_NAMES.items(), strict=True):
            _shade_window(ax, _week(START), _week(END))
            ax.axhline(0, color="#8f8f8f", linewidth=1, zorder=2)
            cut = -STATUTORY_CUT_EUR_L[fuel]
            _reference(ax, cut, f"Statutory cut: \N{MINUS SIGN}{-cut:.4f} EUR/L", EVENT_WEEKS[0])

            gaps = _select(scm_series, fuel=fuel, outcome=PUMP_PRICE, variant="demeaned")
            gaps = gaps.assign(week_rel=assign_week_rel(gaps["date"]))
            gaps = gaps[gaps["week_rel"].between(*EVENT_WEEKS)]
            for pool, line in (("clean_10", "-"), ("clean_strict_6", (0, (4, 1.5)))):
                data = _select(gaps, pool=pool)
                ax.plot(
                    data["week_rel"],
                    data["gap"],
                    color=POOL_COLOURS[pool],
                    linewidth=2,
                    linestyle=line,
                    label=f"Synthetic control gap, {pool}",
                    zorder=4,
                )
            weekly = _select(event_study, fuel=fuel, outcome=PUMP_PRICE, pool="clean_10")
            ax.plot(
                weekly["week_rel"],
                weekly["beta"],
                color=AQUA,
                linewidth=1,
                marker="o",
                markersize=5.5,
                markeredgecolor="white",
                markeredgewidth=0.8,
                label="Event-study DiD, clean_10 (week \N{MINUS SIGN}1 = 0)",
                zorder=3,
            )

            low, high = ax.get_ylim()
            span = high - low
            ax.set_ylim(low - 0.1 * span, high + 0.2 * span)
            top = ax.get_ylim()[1] - 0.03 * span
            spike = _week(SPIKE)
            at_spike = max(
                _select(gaps, date=SPIKE)["gap"].max(), _value(weekly, "beta", date=SPIKE)
            )
            ax.annotate(
                "14 March: price spike\nafter the invasion of Ukraine",
                (spike, at_spike),
                xytext=(spike - 1.2, top),
                ha="right",
                va="top",
                fontsize=8,
                color=MUTED,
                arrowprops={"arrowstyle": "-", "color": MUTED, "linewidth": 0.7, "shrinkB": 5},
            )
            august = [_week(pd.Timestamp(RHINE_SPLIT["aug"][0])), EVENT_LAST_CUT_WEEK]
            bracket = ax.get_ylim()[1] - 0.14 * span
            ax.plot(august, [bracket, bracket], color=MUTED, linewidth=1.2)
            ax.annotate(
                "August: Rhine low water",
                (august[1], bracket),
                xytext=(0, 4),
                textcoords="offset points",
                ha="right",
                fontsize=8,
                color=MUTED,
            )
            ax.set_title(name)
            ax.set_ylabel("Germany minus counterfactual (EUR/L)")
            ax.yaxis.set_major_formatter(lambda y, _: f"{y:.2f}".replace("-", "\N{MINUS SIGN}"))
            ax.set_xlim(EVENT_WEEKS[0] - 0.7, EVENT_WEEKS[1] + 0.7)
        axes[1].set_xticks(range(EVENT_WEEKS[0], EVENT_WEEKS[1] + 1, 4))
        axes[1].xaxis.set_major_formatter(
            lambda x, _: f"{x:+.0f}".replace("-", "\N{MINUS SIGN}") if x else "0"
        )
        axes[1].set_xlabel("Weeks since 6 June 2022, the first bulletin under the tax cut")
        fig.legend(
            *axes[0].get_legend_handles_labels(),
            loc="upper left",
            bbox_to_anchor=(0.027, 0.913),
            ncols=3,
            handlelength=2.8,
        )
        _headings(
            fig,
            "The gap opened within a week and shrank in August, for diesel down to zero",
            "Weekly effect on pump prices. Shaded: Tankrabatt, 1 June to 31 August 2022.",
            "Synthetic control gaps are measured against the average gap from January 2021 to May "
            "2022, event-study effects against the single week of\n30 May 2022, so their levels "
            "can differ by a constant. No confidence bands: with one treated country, clustered "
            "standard errors leave out\nGermany's own shocks (see the placebo tests). "
            "No bulletin was published in the week of 18 April 2022. "
            "Data: European Commission, Weekly Oil Bulletin.",
        )
    return fig


# --- Figure 3 -------------------------------------------------------------------------------


def _permutation_text(units: pd.DataFrame, fuel: str, pool: str) -> str:
    germany = _select(units, fuel=fuel, outcome=PUMP_PRICE, pool=pool, unit=TREATED).iloc[0]
    rank, n_units = int(germany["rank_two_sided"]), int(germany["n_units"])
    return f"rank {rank} of {n_units}, p = {germany['p_two_sided']:.3f}"


def placebo_inference(units: pd.DataFrame, series: pd.DataFrame) -> Figure:
    """In-space placebo gaps (top) and RMSPE ratios (bottom) for ``clean_10``."""
    colours = {TREATED: BLUE, "AT": RED}
    with plt.rc_context(STYLE):
        fig, axes = plt.subplots(
            2, 2, figsize=(12, 9.8), gridspec_kw={"height_ratios": [1.05, 1]}, sharex="row"
        )
        fig.subplots_adjust(
            left=0.085, right=0.975, top=0.885, bottom=0.125, hspace=0.36, wspace=0.2
        )
        for column, (fuel, name) in enumerate(FUEL_NAMES.items()):
            ax = axes[0, column]
            data = _select(series, fuel=fuel, outcome=PUMP_PRICE, pool="clean_10")
            _shade_window(ax, START, END)
            ax.axhline(0, color="#8f8f8f", linewidth=1, zorder=2)
            others = [u for u in data["unit"].unique() if u not in colours]
            for i, unit in enumerate(others):
                gap = _select(data, unit=unit)
                label = f"Other placebos ({len(others)})" if i == 0 else None
                ax.plot(gap["date"], gap["gap"], color=PLACEBO_GREY, linewidth=0.9, label=label)
            for unit, label, width in (
                ("AT", "Austria (placebo)", 1.6),
                (TREATED, "Germany (treated)", 2.4),
            ):
                gap = _select(data, unit=unit)
                ax.plot(
                    gap["date"],
                    gap["gap"],
                    color=colours[unit],
                    linewidth=width,
                    label=label,
                    zorder=4,
                )
            low, high = ax.get_ylim()
            ax.set_ylim(low, high + 0.22 * (high - low))
            austria = _select(data, unit="AT").set_index("date")["gap"]
            peak = austria[START:END].idxmax()
            ax.annotate(
                "Austria: Schwechat\nrefinery outage",
                (peak, austria[peak]),
                xytext=(0.54, 0.97),
                textcoords="axes fraction",
                ha="right",
                va="top",
                fontsize=8,
                color=MUTED,
                arrowprops={"arrowstyle": "-", "color": MUTED, "linewidth": 0.7, "shrinkB": 3},
            )
            ax.set_title(f"{name}: gap to the synthetic control")
            ax.yaxis.set_major_formatter(lambda y, _: f"{y:.1f}".replace("-", "\N{MINUS SIGN}"))
            ax.legend(loc="lower left", fontsize=8)
            ax.margins(x=0.01)
            ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 7)))
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))

            ax = axes[1, column]
            bars = _select(units, fuel=fuel, outcome=PUMP_PRICE, pool="clean_10")
            bars = bars.sort_values("rmspe_ratio")
            drawn = ax.barh(
                [EU27[u] for u in bars["unit"]],
                bars["rmspe_ratio"],
                height=0.62,
                color=[colours.get(u, PLACEBO_GREY) for u in bars["unit"]],
            )
            ax.bar_label(drawn, fmt="{:.1f}", padding=3, fontsize=8, color=INK)
            ax.set_title(f"{name}: RMSPE ratio, during / before the cut", pad=22)
            ax.annotate(
                f"clean_10: {_permutation_text(units, fuel, 'clean_10')}   |   "
                f"clean_strict_6: {_permutation_text(units, fuel, 'clean_strict_6')}",
                (0, 1),
                xycoords="axes fraction",
                xytext=(0, 7),
                textcoords="offset points",
                fontsize=8.5,
                color=MUTED,
            )
            ax.grid(False, axis="y")
            ax.margins(x=0.08, y=0.02)
            ax.tick_params(axis="y", labelcolor=INK)
            ax.set_xlabel("RMSPE ratio")
        axes[0, 0].set_ylabel("Actual minus synthetic (EUR/L)")
        n_10, n_6 = (
            int(_select(units, pool=pool)["n_units"].iloc[0])
            for pool in ("clean_10", "clean_strict_6")
        )
        _headings(
            fig,
            "No placebo country shows a break as large as Germany's",
            "In-space placebo test, pump prices, donor pool clean_10. "
            "Shaded: Tankrabatt, 1 June to 31 August 2022.",
            "Demeaned synthetic control. Each donor is treated as if it had cut its tax and is "
            "compared with the other donors; Germany is never a donor for a placebo.\n"
            f"p = rank / number of countries. It cannot be smaller than 1/{n_10} = {1 / n_10:.3f} "
            f"in clean_10 or 1/{n_6} = {1 / n_6:.3f} in clean_strict_6, so rank 1 is the strongest "
            "result either pool can give, and neither can reach 5%.\n"
            "RMSPE: root mean squared gap, 6 June to 29 August 2022 relative to 11 January 2021 to "
            "30 May 2022. Data: European Commission, Weekly Oil Bulletin.",
        )
    return fig


# --- Figure 4 -------------------------------------------------------------------------------


def pass_through_specifications(
    scm_summary: pd.DataFrame,
    did_summary: pd.DataFrame,
    loo: pd.DataFrame,
    sensitivity: pd.DataFrame,
) -> pd.DataFrame:
    """Pump-price pass-through by fuel for the specifications in figure 4, in display order."""

    def scm(pool: str, variant: str = "demeaned") -> tuple:
        return scm_summary, {"pool": pool, "variant": variant}

    def did(pool: str, spec: str = "static_full") -> tuple:
        return did_summary, {"pool": pool, "spec": spec}

    no_austria = loo, {"pool": "clean_10", "estimator": "scm_demeaned", "dropped": "AT"}
    before_august = (
        sensitivity,
        {"check": "rhine_split", "pool": "clean_strict_6", "variation": "jun_jul"},
    )
    sources = {
        "Demeaned SCM (clean_10)": scm("clean_10"),
        "Demeaned SCM (clean_strict_6)": scm("clean_strict_6"),
        "Demeaned SCM (clean_10, no AT)": no_austria,
        "Demeaned SCM (Jun\N{EN DASH}Jul only, clean_strict_6)": before_august,
        "Classic SCM (clean_10)": scm("clean_10", "classic"),
        "DiD 2022 (clean_10)": did("clean_10", "static_2022"),
        "DiD full sample (clean_10)": did("clean_10"),
        "DiD full sample (clean_strict_6)": did("clean_strict_6"),
        "Demeaned SCM (clean_eurozone_7)": scm("clean_eurozone_7"),
        "Naïve EU-25 benchmark (DiD full sample)": did("eu_naive_25"),
    }
    rows = [
        {
            "specification": name,
            "pool": filters["pool"],
            "fuel": fuel,
            "pass_through_pct": _value(
                table, "pass_through_pct", fuel=fuel, outcome=PUMP_PRICE, **filters
            ),
        }
        for name, (table, filters) in sources.items()
        for fuel in FUEL_NAMES
    ]
    return pd.DataFrame(rows)


def robustness_pass_through(specifications: pd.DataFrame) -> Figure:
    """Point estimates of pass-through from ``pass_through_specifications``."""
    names = list(specifications["specification"].unique())
    values = specifications["pass_through_pct"]
    limits = min(-6.0, values.min() - 12), max(130.0, values.max() + 16)
    with plt.rc_context(STYLE):
        fig, axes = plt.subplots(1, 2, figsize=(12, 6.6), sharey=True, sharex=True)
        fig.subplots_adjust(left=0.285, right=0.98, top=0.795, bottom=0.185, wspace=0.06)
        for ax, (fuel, name) in zip(axes, FUEL_NAMES.items(), strict=True):
            for x, style in ((0, "-"), (100, (0, (6, 4)))):
                ax.axvline(x, color=MUTED, linewidth=1.3, linestyle=style, zorder=1)
            for row in _select(specifications, fuel=fuel).itertuples():
                y, x = names.index(row.specification), row.pass_through_pct
                colour = POOL_COLOURS[row.pool]
                naive = row.pool == "eu_naive_25"
                ax.plot([100, x], [y, y], color=colour, linewidth=1.4, alpha=0.45, zorder=2)
                ax.plot(
                    x,
                    y,
                    marker="D" if naive else POOL_MARKERS[row.pool],
                    markersize=8,
                    color="white" if naive else colour,
                    markeredgecolor=colour if naive else "white",
                    markeredgewidth=1.8 if naive else 1.0,
                    zorder=3,
                )
                ax.annotate(
                    f"{x:.0f}%",
                    (x, y),
                    xytext=(8 if x >= 100 else -8, 0),
                    textcoords="offset points",
                    ha="left" if x >= 100 else "right",
                    va="center",
                    fontsize=8.5,
                    bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.8},
                    zorder=4,
                )
            ax.axhline(len(names) - 1.5, color="#c2c2c2", linewidth=0.8)
            ax.set_title(name, pad=20)
            for x, text in ((0, "none"), (100, "full")):
                ax.annotate(
                    text,
                    (x, 1),
                    xycoords=("data", "axes fraction"),
                    xytext=(0, 4),
                    textcoords="offset points",
                    ha="center",
                    fontsize=8,
                    color=MUTED,
                )
            ax.set_xlim(limits)
            ax.set_xticks(range(0, int(limits[1]) + 1, 25))
            ax.xaxis.set_major_formatter("{x:.0f}%")
            ax.set_xlabel("Pass-through of the statutory cut")
            ax.grid(False, axis="y")
        axes[0].set_yticks(range(len(names)), names)
        axes[0].tick_params(axis="y", labelcolor=INK, labelsize=9)
        axes[0].set_ylim(len(names) - 0.4, -0.6)
        axes[1].tick_params(axis="y", length=0)
        _headings(
            fig,
            "Most of the petrol cut reached the pump; the diesel estimate depends on the method",
            "Estimated share of the tax cut passed on in pump prices, June to August 2022 unless "
            "stated otherwise.\nColour and marker show the donor pool.",
            "Point estimates only: with one treated country the models give no valid confidence "
            "intervals, and the spread across rows is not one. Above 100%, German prices\n"
            "fell by more than the tax relative to the comparison. The naïve benchmark (hollow "
            "diamond) includes countries that cut their own fuel taxes in 2022,\n"
            "which hides part of the German effect. "
            "Data: European Commission, Weekly Oil Bulletin.",
        )
    return fig


# --- Saving and checking --------------------------------------------------------------------


def _visible_texts(fig: Figure) -> Iterator[Text]:
    """Every drawn text. Tick labels outside the axis limits exist but are never drawn."""
    hidden = set()
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            low, high = sorted(axis.get_view_interval())
            for tick in (*axis.get_major_ticks(), *axis.get_minor_ticks()):
                if not low <= tick.get_loc() <= high:
                    hidden |= {id(tick.label1), id(tick.label2)}
    for text in fig.findobj(Text):
        if text.get_visible() and text.get_text().strip() and id(text) not in hidden:
            yield text


def layout_problems(fig: Figure) -> list[str]:
    """Texts that overlap each other or run off the figure."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    # Text.get_window_extent: the Annotation version would include the connector line.
    boxes = [(t.get_text(), Text.get_window_extent(t, renderer)) for t in _visible_texts(fig)]
    width, height = fig.canvas.get_width_height()
    problems = [
        f"off the figure: {text!r}"
        for text, box in boxes
        if box.x0 < 0 or box.y0 < 0 or box.x1 > width or box.y1 > height
    ]
    problems += [
        f"overlap: {a!r} and {b!r}"
        for (a, box_a), (b, box_b) in combinations(boxes, 2)
        if box_a.overlaps(box_b)
    ]
    return problems


def save_figure(fig: Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Without the version stamp the file depends only on the picture.
    fig.savefig(path, dpi=DPI, facecolor="white", metadata={"Software": None})
    plt.close(fig)
