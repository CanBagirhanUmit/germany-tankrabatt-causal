"""Strict checks that the panel must pass before any analysis uses it."""

from __future__ import annotations

import pandas as pd

from tankrabatt.config import EU27, FUELS, PRICE_BOUNDS_EUR_L

KEYS = ["date", "country_code", "fuel"]
PRICES = ["price_with_tax_eur_l", "price_ex_tax_eur_l"]


class PanelValidationError(ValueError):
    """The panel violates at least one integrity rule."""


def _examples(rows: pd.DataFrame, limit: int = 3) -> str:
    keys = rows[KEYS].head(limit).itertuples(index=False)
    shown = "; ".join(f"{pd.Timestamp(d).date()} {c} {f}" for d, c, f in keys)
    return f"{len(rows)} row(s), e.g. {shown}"


def find_gaps(panel: pd.DataFrame) -> pd.DataFrame:
    """Country-fuel-date cells absent although at least one series reported that date."""
    expected = pd.MultiIndex.from_product(
        [sorted(panel["date"].unique()), sorted(EU27), FUELS], names=KEYS
    )
    observed = pd.MultiIndex.from_frame(panel.dropna(subset=PRICES)[KEYS])
    return expected.difference(observed).to_frame(index=False)


def validate_panel(panel: pd.DataFrame) -> pd.DataFrame:
    """Raise ``PanelValidationError`` listing every violated rule; return reporting gaps.

    An absent country is an error. Isolated missing weeks are legitimate in the source,
    so they are returned for documentation instead.
    """
    problems = []

    def check(bad: pd.Series, message: str) -> None:
        if bad.any():
            problems.append(f"{message}: {_examples(panel[bad])}")

    check(panel.duplicated(KEYS, keep=False), "duplicate (date, country_code, fuel) keys")

    for fuel in FUELS:
        present = set(panel.loc[panel["fuel"] == fuel, "country_code"])
        if missing := sorted(set(EU27) - present):
            problems.append(f"EU-27 countries without {fuel} data: {', '.join(missing)}")
        if extra := sorted(present - set(EU27)):
            problems.append(f"unexpected country codes in {fuel}: {', '.join(extra)}")

    check(panel[PRICES].isna().any(axis=1), "missing price")
    low, high = PRICE_BOUNDS_EUR_L
    for column in PRICES:
        price = panel[column]
        check(price <= 0, f"non-positive {column}")
        check(
            (price > 0) & ~price.between(low, high),
            f"{column} outside {low:.2f}-{high:.2f} EUR/L (unit error?)",
        )
    check(
        panel["price_with_tax_eur_l"] <= panel["price_ex_tax_eur_l"],
        "price with tax not above price without tax",
    )
    check(~panel["vat_rate"].between(0.05, 0.30), "missing or implausible VAT rate")

    if problems:
        raise PanelValidationError("Panel validation failed:\n  - " + "\n  - ".join(problems))
    return find_gaps(panel)
