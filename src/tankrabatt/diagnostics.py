"""Descriptive checks on the panel: coverage, statutory cut and donor contamination."""

from __future__ import annotations

import pandas as pd

from tankrabatt.config import (
    CONTAMINATION_THRESHOLD_EUR_L,
    EU27,
    FUELS,
    SCAN_SHIFTS,
    STATUTORY_CUT_EUR_L,
    TREATMENT_END,
    TREATMENT_START,
    WINDOWS,
)

SERIES = ["country_code", "fuel"]


def coverage_summary(panel: pd.DataFrame) -> dict[str, object]:
    dates = pd.Series(sorted(panel["date"].unique()))
    by_period = panel.groupby("period")["date"].nunique()
    start, end = pd.Timestamp(TREATMENT_START), pd.Timestamp(TREATMENT_END)
    gaps = dates[dates.diff().dt.days > 7]
    return {
        "first_date": dates.min().date(),
        "last_date": dates.max().date(),
        "weeks_total": len(dates),
        **{f"weeks_{p}": int(by_period.get(p, 0)) for p in ("pre", "treatment", "post")},
        "last_date_before_2022-06-01": dates[dates < start].max().date(),
        "first_date_from_2022-06-01": dates[dates >= start].min().date(),
        "last_date_before_2022-09-01": dates[dates <= end].max().date(),
        "first_date_from_2022-09-01": dates[dates > end].min().date(),
        "dates_following_a_skipped_bulletin": " ".join(str(d.date()) for d in gaps),
    }


def missingness(panel: pd.DataFrame) -> pd.DataFrame:
    """Missing weekly observations per country and fuel, relative to all bulletin dates."""
    n_dates = panel["date"].nunique()
    complete = panel.dropna(subset=["price_with_tax_eur_l", "price_ex_tax_eur_l"])
    counts = complete.pivot_table(
        index="country_code", columns="fuel", values="date", aggfunc="nunique"
    )
    counts = counts.reindex(index=sorted(EU27), columns=list(FUELS)).fillna(0).astype(int)
    return n_dates - counts


def window_means(panel: pd.DataFrame, window: str) -> pd.DataFrame:
    start, end = (pd.Timestamp(d) for d in WINDOWS[window])
    inside = panel[panel["date"].between(start, end)]
    if inside.empty:
        raise ValueError(f"No observations in window {window}")
    return inside.groupby(SERIES)[["implied_tax_eur_l", "price_ex_tax_eur_l", "vat_rate"]].mean()


def tax_shift(panel: pd.DataFrame, before: str, after: str) -> pd.DataFrame:
    """Change in implied tax between two windows, raw and net of price-driven VAT.

    With VAT rate v, ex-tax price p and excise e, implied tax is v * (p + e) + e. It rises
    with p even when no tax rule changes. ``policy`` removes that part, v_after * (change
    in p), leaving only the effect of changed excise and VAT rates.
    """
    start, end = window_means(panel, before), window_means(panel, after)
    raw = end["implied_tax_eur_l"] - start["implied_tax_eur_l"]
    price_change = end["price_ex_tax_eur_l"] - start["price_ex_tax_eur_l"]
    return pd.DataFrame({"raw": raw, "policy": raw - end["vat_rate"] * price_change})


def is_shift(change: pd.Series | pd.DataFrame) -> pd.Series | pd.DataFrame:
    # Rounding keeps shifts of exactly the threshold from being lost to float error.
    return change.abs().round(6) >= CONTAMINATION_THRESHOLD_EUR_L


def contamination_scan(
    panel: pd.DataFrame, shifts: dict[str, tuple[str, str]] = SCAN_SHIFTS
) -> pd.DataFrame:
    """One row per country and fuel with every shift, sorted by largest raw shift."""
    parts = {name: tax_shift(panel, *windows) for name, windows in shifts.items()}
    raw = pd.DataFrame({f"{name}_raw": part["raw"] for name, part in parts.items()})
    policy = pd.DataFrame({f"{name}_policy": part["policy"] for name, part in parts.items()})
    scan = pd.concat([raw, policy], axis=1)
    scan["flag_raw"] = is_shift(raw).any(axis=1)
    scan["flag_policy"] = is_shift(policy).any(axis=1)
    scan["max_abs_raw"] = raw.abs().max(axis=1)
    scan = scan.reset_index()
    order = scan["fuel"].map({fuel: i for i, fuel in enumerate(FUELS)})
    return (
        scan.assign(_order=order)
        .sort_values(["_order", "max_abs_raw", "country_code"], ascending=[True, False, True])
        .drop(columns="_order")
        .reset_index(drop=True)
    )


def statutory_check(panel: pd.DataFrame) -> pd.DataFrame:
    """Germany's implied tax around the cut compared with the statutory amounts."""
    germany = panel[panel["country_code"] == "DE"]
    rows = []
    for fuel in FUELS:
        means = {
            w: window_means(germany, w).loc[("DE", fuel), "implied_tax_eur_l"]
            for w in ("2022-05", "2022-06..08", "2022-09")
        }
        cut = tax_shift(germany, "2022-05", "2022-06..08").loc[("DE", fuel)]
        expiry = tax_shift(germany, "2022-06..08", "2022-09").loc[("DE", fuel)]
        rows.append(
            {
                "fuel": fuel,
                "tax_2022_05": means["2022-05"],
                "tax_2022_06_08": means["2022-06..08"],
                "tax_2022_09": means["2022-09"],
                "cut_raw": cut["raw"],
                "cut_policy": cut["policy"],
                "statutory_cut": -STATUTORY_CUT_EUR_L[fuel],
                "expiry_raw": expiry["raw"],
                "expiry_policy": expiry["policy"],
            }
        )
    return pd.DataFrame(rows)


def to_long(section: str, table: pd.DataFrame, ids: list[str]) -> pd.DataFrame:
    """Stack a wide table into section/country_code/fuel/metric/value rows."""
    table = table.round(6)
    long = table.melt(id_vars=ids, var_name="metric", value_name="value")
    return long.assign(section=section).reindex(
        columns=["section", "country_code", "fuel", "metric", "value"]
    )
