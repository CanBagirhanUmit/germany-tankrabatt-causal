"""Data preparation and pass-through accounting shared by all estimators."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

import numpy as np
import pandas as pd

from tankrabatt.config import STATUTORY_CUT_EUR_L, TREATED, VAT_RATE_DE


def wide_prices(
    panel: pd.DataFrame, fuel: str, outcome: str, donors: Sequence[str]
) -> pd.DataFrame:
    """Dates by countries, Germany first. Every estimator needs this table to be complete."""
    if TREATED in donors:
        raise ValueError(f"{TREATED} cannot be its own donor")
    prices = panel[panel["fuel"] == fuel]
    # pivot() raises on duplicate keys; pivot_table() would average them silently.
    wide = prices.pivot(index="date", columns="country_code", values=outcome)  # noqa: PD010
    columns = [TREATED, *donors]
    if absent := [c for c in columns if c not in wide]:
        raise ValueError(f"Countries not in the panel: {', '.join(absent)}")
    wide = wide[columns]
    if wide.isna().any(axis=None):
        raise ValueError(f"Missing {outcome} values for {fuel}")
    return wide


def in_window(dates: pd.DatetimeIndex, window: tuple[date, date]) -> np.ndarray:
    start, end = (pd.Timestamp(d) for d in window)
    return np.asarray((dates >= start) & (dates <= end))


def pass_through_pct(att: float, fuel: str, outcome: str) -> float:
    """Share of the statutory cut that reached the pump, in percent.

    Germany's prices obey dP_with = (1 + VAT) * dP_ex - cut. The pre-tax effect therefore
    implies a pump-price effect, and both outcomes can be read on the same scale: a pre-tax
    effect of zero is 100% pass-through, a positive one is margin capture.
    """
    cut = STATUTORY_CUT_EUR_L[fuel]
    if outcome == "price_with_tax_eur_l":
        att_with_tax = att
    elif outcome == "price_ex_tax_eur_l":
        att_with_tax = (1 + VAT_RATE_DE) * att - cut
    else:
        raise ValueError(f"Unknown outcome {outcome!r}")
    return -att_with_tax / cut * 100


def add_identity_gap(summary: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Add ``identity_gap_eur_l``: with-tax ATT minus the one implied by the pre-tax ATT.

    The identity is exact for Germany's own prices but not for the ATTs, because donors have
    other VAT rates and, in synthetic control, each outcome gets its own weights. A gap that
    is large relative to the ATT means the two outcomes tell different stories.
    """
    att = summary.pivot(index=keys, columns="outcome", values="att_treatment")  # noqa: PD010
    cut = att.index.get_level_values("fuel").map(STATUTORY_CUT_EUR_L)
    implied = (1 + VAT_RATE_DE) * att["price_ex_tax_eur_l"] - cut
    gap = (att["price_with_tax_eur_l"] - implied).rename("identity_gap_eur_l")
    return summary.merge(gap.reset_index(), on=keys, how="left", validate="many_to_one")
