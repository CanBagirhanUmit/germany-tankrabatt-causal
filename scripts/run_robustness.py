"""Run placebo tests and robustness checks and save the tables to outputs/tables/."""

from __future__ import annotations

import sys
from itertools import product

import pandas as pd

from tankrabatt.config import (
    DONOR_POOLS,
    FUELS,
    OUTCOMES,
    PRIMARY_POOLS,
    PROCESSED_DIR,
    STRICT_POOL_NO_EE,
    TABLES_DIR,
)
from tankrabatt.models.common import label, save_tables
from tankrabatt.models.inference import (
    leave_one_out,
    march_exclusion,
    placebo_in_space,
    placebo_in_time,
    reduced_pool,
    rhine_split,
)
from tankrabatt.panel import load_panel

SERIES = list(product(FUELS, OUTCOMES))
LOO_POOL = "clean_10"


def run_placebos(panel: pd.DataFrame) -> dict[str, pd.DataFrame]:
    units, series, in_time = [], [], []
    for (fuel, outcome), pool in product(SERIES, PRIMARY_POOLS):
        ids = {"fuel": fuel, "outcome": outcome, "pool": pool}
        donors = DONOR_POOLS[pool]
        table, gaps = placebo_in_space(panel, fuel, outcome, donors)
        units.append(label(table, **ids))
        series.append(label(gaps, **ids))
        in_time.append({**ids, **placebo_in_time(panel, fuel, outcome, donors)})
    return {
        "placebo_in_space": pd.concat(units, ignore_index=True),
        "placebo_in_space_series": pd.concat(series, ignore_index=True),
        "placebo_in_time": pd.DataFrame(in_time),
    }


def run_leave_one_out(panel: pd.DataFrame) -> pd.DataFrame:
    parts = []
    for fuel, outcome in SERIES:
        table = leave_one_out(panel, fuel, outcome, DONOR_POOLS[LOO_POOL])
        parts.append(label(table, fuel=fuel, outcome=outcome, pool=LOO_POOL))
    return pd.concat(parts, ignore_index=True)


def run_sensitivity(panel: pd.DataFrame) -> pd.DataFrame:
    parts = []
    for check in (rhine_split, march_exclusion):
        for (fuel, outcome), pool in product(SERIES, PRIMARY_POOLS):
            table = check(panel, fuel, outcome, DONOR_POOLS[pool])
            parts.append(label(table, fuel=fuel, outcome=outcome, pool=pool))
    for fuel, outcome in SERIES:
        pools = DONOR_POOLS["clean_strict_6"], STRICT_POOL_NO_EE
        table = reduced_pool(panel, fuel, outcome, *pools, "clean_strict_5_no_ee")
        parts.append(label(table, fuel=fuel, outcome=outcome, pool="clean_strict_6"))
    table = pd.concat(parts, ignore_index=True)
    counts = ["n_weeks_effect", "n_weeks_pre"]
    table[counts] = table[counts].astype("Int64")
    first = ["check", "fuel", "outcome", "pool", "estimator", "variation"]
    return table[first + [c for c in table if c not in first]]


def print_summary(tables: dict[str, pd.DataFrame]) -> None:
    def show(title: str, table: pd.DataFrame) -> None:
        print(f"\n{title}\n{table.to_string(index=False, float_format=lambda x: f'{x:.4f}')}")

    space = tables["placebo_in_space"]
    germany = space[space["is_treated"]]
    ids = ["fuel", "outcome", "pool"]
    ranks = [c for c in space if c.startswith(("rank_", "p_", "n_units"))]
    show(
        "In-space placebos: Germany, unfiltered",
        germany[
            [*ids, "treat_att", "rmspe_ratio", *(c for c in ranks if not c.endswith("_filtered"))]
        ],
    )
    show(
        "In-space placebos: Germany, filtered",
        germany[[*ids, *(c for c in ranks if c.endswith("_filtered"))]],
    )
    show("In-time placebo, summer 2021", tables["placebo_in_time"])
    show("Leave-one-out", tables["loo_sensitivity"].drop(columns=["pool", "n_donors"]))
    show("Timing and anomalies", tables["sensitivity_checks"].drop(columns="baseline_att"))


def main() -> int:
    try:
        panel = load_panel(PROCESSED_DIR)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    tables = run_placebos(panel)
    tables["loo_sensitivity"] = run_leave_one_out(panel)
    tables["sensitivity_checks"] = run_sensitivity(panel)
    print_summary(tables)

    print()
    for path, n_rows in save_tables(tables, TABLES_DIR):
        print(f"Wrote {path} ({n_rows} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
