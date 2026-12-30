"""Estimate every model and save the result tables to outputs/tables/."""

from __future__ import annotations

import sys
from itertools import product

import pandas as pd

from tankrabatt.config import (
    DID_WINDOWS,
    DONOR_POOLS,
    FUELS,
    OUTCOMES,
    PRIMARY_POOL,
    PROCESSED_DIR,
    TABLES_DIR,
)
from tankrabatt.models.common import add_identity_gap
from tankrabatt.models.did import event_study, static_did
from tankrabatt.models.dynamics import on_off_dynamics
from tankrabatt.models.scm import VARIANTS, run_scm
from tankrabatt.panel import load_panel

RUNS = list(product(FUELS, OUTCOMES, DONOR_POOLS))


def label(table: pd.DataFrame, **ids: str) -> pd.DataFrame:
    """Put identifying columns in front of a result table."""
    return pd.concat([pd.DataFrame(ids, index=table.index), table], axis=1)


def run_did(panel: pd.DataFrame) -> dict[str, pd.DataFrame]:
    summaries, weekly = [], []
    for fuel, outcome, pool in RUNS:
        ids = {"fuel": fuel, "outcome": outcome, "pool": pool}
        donors = DONOR_POOLS[pool]
        for spec, window in DID_WINDOWS.items():
            result = static_did(panel, fuel, outcome, donors, window)
            summaries.append({**ids, "spec": spec, **result})
        table, result = event_study(panel, fuel, outcome, donors)
        summaries.append({**ids, "spec": "event_study", **result})
        weekly.append(label(table, **ids))
    summary = add_identity_gap(pd.DataFrame(summaries), ["fuel", "pool", "spec"])
    return {"did_summary": summary, "event_study": pd.concat(weekly, ignore_index=True)}


def run_synthetic_control(panel: pd.DataFrame) -> dict[str, pd.DataFrame]:
    summaries, weights, series, dynamics = [], [], [], []
    for (fuel, outcome, pool), variant in product(RUNS, VARIANTS):
        ids = {"fuel": fuel, "outcome": outcome, "pool": pool, "variant": variant}
        summary, fit = run_scm(panel, fuel, outcome, DONOR_POOLS[pool], variant)
        summaries.append({**ids, **summary})

        ranked = fit.weights.sort_values(ascending=False, kind="stable")
        weights.append(label(ranked.rename_axis("donor").reset_index(), **ids))

        columns = {"actual": fit.actual, "synthetic": fit.synthetic, "gap": fit.gap}
        series.append(label(pd.DataFrame(columns).reset_index(), **ids))

        if pool == PRIMARY_POOL:
            dynamics.append(label(on_off_dynamics(fit.gap, fuel, outcome), **ids))
    return {
        "scm_summary": add_identity_gap(pd.DataFrame(summaries), ["fuel", "pool", "variant"]),
        "scm_weights": pd.concat(weights, ignore_index=True),
        "scm_series": pd.concat(series, ignore_index=True),
        "on_off_dynamics": pd.concat(dynamics, ignore_index=True),
    }


def print_headline(did: pd.DataFrame, scm: pd.DataFrame) -> None:
    both = pd.concat(
        [did.rename(columns={"spec": "model"}), scm.rename(columns={"variant": "model"})]
    )
    print("\nATT June-August 2022 (EUR/L) and pass-through (%)")
    table = both.pivot_table(
        index=["fuel", "outcome", "pool"],
        columns="model",
        values=["att_treatment", "pass_through_pct"],
    )
    models = [*DID_WINDOWS, "event_study", *VARIANTS]
    for value, decimals in (("att_treatment", 4), ("pass_through_pct", 1)):
        print(f"\n{value}")
        print(table[value][models].sort_index(ascending=[False, False, True]).round(decimals))


def main() -> int:
    try:
        panel = load_panel(PROCESSED_DIR)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    tables = run_did(panel) | run_synthetic_control(panel)
    with pd.option_context("display.width", 120, "display.max_columns", None):
        print_headline(tables["did_summary"], tables["scm_summary"])

    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    print()
    for name, table in tables.items():
        path = TABLES_DIR / f"{name}.csv"
        table.to_csv(
            path, index=False, lineterminator="\n", float_format="%.10g", date_format="%Y-%m-%d"
        )
        print(f"Wrote {path} ({len(table)} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
