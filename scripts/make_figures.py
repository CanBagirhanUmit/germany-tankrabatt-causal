"""Draw the figures from the tables in outputs/tables/ and save them to outputs/figures/."""

from __future__ import annotations

import sys

import pandas as pd

from tankrabatt import plotting
from tankrabatt.config import FIGURES_DIR, TABLES_DIR

DATED = ("scm_series", "event_study", "placebo_in_space_series")
UNDATED = (
    "scm_summary",
    "did_summary",
    "placebo_in_space",
    "loo_sensitivity",
    "sensitivity_checks",
)


def main() -> int:
    try:
        tables = {
            name: pd.read_csv(TABLES_DIR / f"{name}.csv", parse_dates=["date"]) for name in DATED
        }
        for name in UNDATED:
            tables[name] = pd.read_csv(TABLES_DIR / f"{name}.csv")
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}. Run run_models.py and run_robustness.py first.", file=sys.stderr)
        return 1

    specifications = plotting.pass_through_specifications(
        tables["scm_summary"],
        tables["did_summary"],
        tables["loo_sensitivity"],
        tables["sensitivity_checks"],
    )
    figures = {
        "fig1_actual_vs_synthetic": plotting.actual_vs_synthetic(tables["scm_series"]),
        "fig2_event_study_and_gap": plotting.event_study_and_gap(
            tables["scm_series"], tables["event_study"]
        ),
        "fig3_placebo_inference": plotting.placebo_inference(
            tables["placebo_in_space"], tables["placebo_in_space_series"]
        ),
        "fig4_robustness_pass_through": plotting.robustness_pass_through(specifications),
    }
    failed = False
    for name, fig in figures.items():
        for problem in plotting.layout_problems(fig):
            print(f"ERROR: {name}: {problem}", file=sys.stderr)
            failed = True
        path = FIGURES_DIR / f"{name}.png"
        plotting.save_figure(fig, path)
        print(f"Wrote {path}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
