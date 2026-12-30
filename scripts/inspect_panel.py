"""Print the session 1 diagnostics and save them to outputs/tables/."""

from __future__ import annotations

import sys

import pandas as pd

from tankrabatt.config import (
    CONTAMINATION_THRESHOLD_EUR_L,
    EARLY_SHIFTS,
    FUELS,
    PROCESSED_DIR,
    SCAN_SHIFTS,
    TABLES_DIR,
)
from tankrabatt.diagnostics import (
    contamination_scan,
    coverage_summary,
    missingness,
    statutory_check,
    to_long,
)
from tankrabatt.panel import load_panel


def heading(text: str) -> None:
    print(f"\n{text}\n{'-' * len(text)}")


def show(table: pd.DataFrame) -> None:
    print(table.to_string(index=False, float_format=lambda x: f"{x:+.4f}"))


def main() -> int:
    try:
        panel = load_panel(PROCESSED_DIR)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    heading("1. Coverage")
    coverage = coverage_summary(panel)
    for name, value in coverage.items():
        print(f"{name:36s} {value}")

    heading("2. Missing weekly observations")
    missing = missingness(panel)
    incomplete = missing[missing.gt(0).any(axis=1)]
    print(incomplete.to_string() if len(incomplete) else "None: all 27 countries are complete.")

    heading("3. Germany: implied tax vs. statutory cut (EUR/L)")
    statutory = statutory_check(panel)
    print(statutory.set_index("fuel").T.to_string(float_format=lambda x: f"{x:+.4f}"))

    threshold = f"{CONTAMINATION_THRESHOLD_EUR_L:.2f}"
    heading(f"4. Donor-pool scan: change in implied tax (EUR/L, flag at >= {threshold})")
    for name, (before, after) in SCAN_SHIFTS.items():
        print(f"{name}: {before} vs {after}")
    print("raw = observed change; policy = change net of VAT on the moving ex-tax price")
    scan = contamination_scan(panel)
    for fuel in FUELS:
        print(f"\n{fuel}")
        show(scan[scan["fuel"] == fuel].drop(columns=["fuel", "max_abs_raw"]))

    heading("5. Supplement: tax changes already inside the February 2022 baseline")
    for name, (before, after) in EARLY_SHIFTS.items():
        print(f"{name}: {before} vs {after}")
    early = contamination_scan(panel, EARLY_SHIFTS)
    show(early[early["flag_raw"] | early["flag_policy"]].drop(columns="max_abs_raw"))

    ids = ["country_code", "fuel"]
    report = pd.concat(
        [
            to_long("coverage", pd.DataFrame([coverage]), []),
            to_long(
                "missing_weeks",
                missing.reset_index().melt("country_code", var_name="fuel", value_name="n_missing"),
                ids,
            ),
            to_long("germany_statutory", statutory.assign(country_code="DE"), ids),
            to_long("donor_scan", scan, ids),
            to_long("donor_scan_supplement", early, ids),
        ],
        ignore_index=True,
    )
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    outputs = {"session1_diagnostics.csv": report, "session1_donor_scan.csv": scan}
    print()
    for name, table in outputs.items():
        table.to_csv(TABLES_DIR / name, index=False, lineterminator="\n", float_format="%.6f")
        print(f"Wrote {TABLES_DIR / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
