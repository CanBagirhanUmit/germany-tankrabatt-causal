"""Placebo inference and robustness checks for one treated country and few donors.

In-space placebo test
---------------------
The cut is assigned to every donor in turn and the demeaned synthetic control is estimated
again. If Germany's gap is the effect of the cut, it should be unusual among these placebo gaps
(Abadie, Diamond and Hainmueller 2010). Germany is **never** a donor for a placebo unit: its
prices really were cut in June 2022, so it would push the counterfactual of every placebo down
and create gaps where there are none. With J donors, Germany is therefore compared with J
countries and every placebo with the J - 1 others, and N = J + 1 units are ranked.

The test statistic is the RMSPE under treatment divided by the RMSPE before it. It ignores the
sign of the gap, so its p-value is two-sided. The one-sided version counts only gaps in the
direction expected beforehand (Abadie 2021): a fall for pump prices, which is what the cut was
meant to achieve, and a rise for pre-tax prices, which is what sellers keeping part of the cut
would look like. For pre-tax prices "no effect" means full pass-through, so a large p-value
there is no evidence against the policy.

A p-value is a rank divided by N and can never be below 1 / N. With 7 or 11 units it cannot
reach 5%, whatever the data look like.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

import numpy as np
import pandas as pd

from tankrabatt.config import (
    DID_WINDOWS,
    FAKE_PRE_PERIOD,
    FAKE_TREATMENT_PERIOD,
    MARCH_2022,
    PLACEBO_RMSPE_FILTER,
    PRE_PERIOD,
    RHINE_SPLIT,
    SPRING_2022,
    STATUTORY_CUT_EUR_L,
    TREATED,
    TREATMENT_PERIOD,
    VAT_RATE_DE,
)
from tankrabatt.models.common import in_window, pass_through_pct, wide_prices
from tankrabatt.models.did import static_did
from tankrabatt.models.scm import SyntheticControl, fit_synthetic_control

VARIANT = "demeaned"
NO_DROP = "none"
# Outcome -> sign of the gap under the one-sided alternative.
ALTERNATIVE = {"price_with_tax_eur_l": -1, "price_ex_tax_eur_l": 1}


# --- In-space placebos ----------------------------------------------------------------------


def permutation_test(statistic: pd.Series, treated: str = TREATED) -> dict[str, float]:
    """Rank of the treated unit (1 = largest) and its p-value, rank / N.

    Ties count against the treated unit.
    """
    if statistic.isna().any():
        raise ValueError("The test statistic is missing for some units")
    rank, n_units = int((statistic >= statistic[treated]).sum()), len(statistic)
    return {"rank": rank, "n_units": n_units, "p": rank / n_units, "p_min": 1 / n_units}


def placebo_fits(wide: pd.DataFrame) -> dict[str, SyntheticControl]:
    """Germany's fit on all donors, then one per donor on the other donors without Germany."""
    without_germany = wide.drop(columns=TREATED)
    fits = {TREATED: fit_synthetic_control(wide, VARIANT)}
    for country in without_germany:
        fits[country] = fit_synthetic_control(without_germany, VARIANT, treated=country)
    return fits


def _directional_rmspe(gap: pd.Series, sign: int) -> float:
    """RMSPE that counts only gaps with the given sign."""
    return float(np.sqrt((np.maximum(sign * gap, 0.0) ** 2).mean()))


def placebo_in_space(
    panel: pd.DataFrame, fuel: str, outcome: str, donors: Sequence[str]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One row per unit with its fit statistics, and the weekly gaps behind them.

    Ranks are given for every unit. P-values are only given for Germany, the unit the test is
    about. The filtered test leaves out placebos whose RMSPE before the cut is more than
    ``PLACEBO_RMSPE_FILTER`` times Germany's.
    """
    sign = ALTERNATIVE[outcome]
    rows, series = [], []
    for unit, fit in placebo_fits(wide_prices(panel, fuel, outcome, donors)).items():
        pre, during = fit.rmspe(PRE_PERIOD), fit.rmspe(TREATMENT_PERIOD)
        treated_gap = fit.gap[in_window(fit.gap.index, TREATMENT_PERIOD)]
        rows.append(
            {
                "unit": unit,
                "is_treated": unit == TREATED,
                "n_donors": len(fit.weights),
                "pre_rmspe": pre,
                "spring_pre_rmspe": fit.rmspe(SPRING_2022),
                "treat_rmspe": during,
                "treat_att": fit.mean_gap(TREATMENT_PERIOD),
                "rmspe_ratio": during / pre,
                "rmspe_ratio_one_sided": _directional_rmspe(treated_gap, sign) / pre,
            }
        )
        columns = {"actual": fit.actual, "synthetic": fit.synthetic, "gap": fit.gap}
        table = pd.DataFrame(columns).reset_index()
        table.insert(0, "unit", unit)
        series.append(table)

    units = pd.DataFrame(rows).set_index("unit")
    limit = PLACEBO_RMSPE_FILTER * units.loc[TREATED, "pre_rmspe"]
    units["kept_by_filter"] = units["pre_rmspe"] <= limit
    units["one_sided_alternative"] = "price falls" if sign < 0 else "price rises"
    samples = {"": units, "_filtered": units[units["kept_by_filter"]]}
    statistics = {"two_sided": "rmspe_ratio", "one_sided": "rmspe_ratio_one_sided"}
    for suffix, sample in samples.items():
        for side, column in statistics.items():
            units[f"rank_{side}{suffix}"] = (
                sample[column].rank(ascending=False, method="max").astype("Int64")
            )
            test = permutation_test(sample[column])
            units.loc[TREATED, f"p_{side}{suffix}"] = test["p"]
        units.loc[TREATED, f"p_min{suffix}"] = test["p_min"]
        units[f"n_units{suffix}"] = test["n_units"]
    units = units.sort_values("rmspe_ratio", ascending=False, kind="stable").reset_index()
    return units, pd.concat(series, ignore_index=True)


# --- In-time placebo ------------------------------------------------------------------------


def fake_pass_through_pct(att: float, fuel: str, outcome: str) -> float:
    """Pump-price effect as a share of the 2022 cut, for a period in which no tax was cut.

    ``pass_through_pct`` does not apply: for pre-tax prices it subtracts the statutory cut,
    which did not exist in 2021, and would turn a perfect zero into 100%. Without a cut,
    dP_with = (1 + VAT) * dP_ex, and the correct answer is 0% for both outcomes.
    """
    att_with_tax = att if outcome == "price_with_tax_eur_l" else (1 + VAT_RATE_DE) * att
    return -att_with_tax / STATUTORY_CUT_EUR_L[fuel] * 100


def placebo_in_time(
    panel: pd.DataFrame, fuel: str, outcome: str, donors: Sequence[str]
) -> dict[str, object]:
    """Pretend the cut happened in June-August 2021. Any effect found is an error."""
    wide = wide_prices(panel, fuel, outcome, donors)
    wide = wide[in_window(wide.index, (FAKE_PRE_PERIOD[0], FAKE_TREATMENT_PERIOD[1]))]
    fit = fit_synthetic_control(wide, VARIANT, pre_period=FAKE_PRE_PERIOD)
    att = fit.mean_gap(FAKE_TREATMENT_PERIOD)
    pre, during = fit.rmspe(FAKE_PRE_PERIOD), fit.rmspe(FAKE_TREATMENT_PERIOD)
    return {
        "fake_att": att,
        "fake_pass_through_pct": fake_pass_through_pct(att, fuel, outcome),
        "pre_rmspe": pre,
        "fake_treat_rmspe": during,
        "rmspe_ratio": during / pre,
        "n_weeks_pre": int(in_window(wide.index, FAKE_PRE_PERIOD).sum()),
        "n_weeks_fake": int(in_window(wide.index, FAKE_TREATMENT_PERIOD).sum()),
        "top_weights": format_weights(fit.weights),
    }


# --- Leave-one-out --------------------------------------------------------------------------


def format_weights(weights: pd.Series, top: int = 3) -> str:
    """The largest donor weights as text, for example ``FI 0.62; EE 0.33``."""
    ranked = weights.sort_values(ascending=False, kind="stable").head(top)
    return "; ".join(f"{country} {w:.3f}" for country, w in ranked.items() if w >= 0.0005)


def equal_weight_gap(wide: pd.DataFrame) -> pd.Series:
    """Germany minus the donor average, net of the mean difference in ``PRE_PERIOD``.

    This is the counterfactual behind the full-sample DiD: its mean during the cut equals the
    DiD estimate. It gives DiD a pre-period RMSPE that can be compared with synthetic control.
    """
    gap = wide[TREATED] - wide.drop(columns=TREATED).mean(axis=1)
    return gap - gap[in_window(wide.index, PRE_PERIOD)].mean()


def _rmspe(gap: pd.Series, window: tuple[date, date]) -> float:
    return float(np.sqrt((gap[in_window(gap.index, window)] ** 2).mean()))


def leave_one_out(
    panel: pd.DataFrame, fuel: str, outcome: str, donors: Sequence[str]
) -> pd.DataFrame:
    """Drop each donor in turn. The first row per estimator, ``none``, keeps all of them."""
    rows = []
    for dropped in (NO_DROP, *donors):
        kept = [c for c in donors if c != dropped]
        wide = wide_prices(panel, fuel, outcome, kept)
        fit = fit_synthetic_control(wide, VARIANT)
        did = static_did(panel, fuel, outcome, kept, DID_WINDOWS["static_full"])
        equal = pd.Series(1 / len(kept), index=kept)
        for estimator, att, gap, weights in (
            ("scm_demeaned", fit.mean_gap(TREATMENT_PERIOD), fit.gap, fit.weights),
            ("did_static_full", did["att_treatment"], equal_weight_gap(wide), equal),
        ):
            top = f"equal, 1/{len(kept)} each" if weights is equal else format_weights(weights)
            rows.append(
                {
                    "estimator": estimator,
                    "dropped": dropped,
                    "n_donors": len(kept),
                    "att": att,
                    "pass_through_pct": pass_through_pct(att, fuel, outcome),
                    "pre_rmspe": _rmspe(gap, PRE_PERIOD),
                    "spring_pre_rmspe": _rmspe(gap, SPRING_2022),
                    "top_weights": top,
                }
            )
    table = pd.DataFrame(rows).sort_values("estimator", ascending=False, kind="stable")
    baseline = table[table["dropped"] == NO_DROP].set_index("estimator")
    for column, name in (("att", "att_shift"), ("pass_through_pct", "pass_through_shift_pp")):
        shift = table[column] - table["estimator"].map(baseline[column])
        table.insert(table.columns.get_loc("pass_through_pct") + 1, name, shift)
    return table.reset_index(drop=True)


# --- Timing and anomalies -------------------------------------------------------------------


def _comparison(
    check: str, estimator: str, variation: str, fuel: str, outcome: str, att: float, base: float
) -> dict[str, object]:
    pass_through, reference = (pass_through_pct(x, fuel, outcome) for x in (att, base))
    return {
        "check": check,
        "estimator": estimator,
        "variation": variation,
        "att": att,
        "pass_through_pct": pass_through,
        "baseline_att": base,
        "baseline_pass_through_pct": reference,
        "att_shift": att - base,
        "pass_through_shift_pp": pass_through - reference,
    }


def rhine_split(
    panel: pd.DataFrame, fuel: str, outcome: str, donors: Sequence[str]
) -> pd.DataFrame:
    """Demeaned SCM effect in June-July and in August. The weights are the same for both."""
    fit = fit_synthetic_control(wide_prices(panel, fuel, outcome, donors), VARIANT)
    base = fit.mean_gap(TREATMENT_PERIOD)
    rows = []
    for name, window in RHINE_SPLIT.items():
        att = fit.mean_gap(window)
        row = _comparison("rhine_split", "scm_demeaned", name, fuel, outcome, att, base)
        rows.append(row | {"n_weeks_effect": int(in_window(fit.gap.index, window).sum())})
    return pd.DataFrame(rows)


def march_exclusion(
    panel: pd.DataFrame, fuel: str, outcome: str, donors: Sequence[str]
) -> pd.DataFrame:
    """DiD without March 2022, when prices spiked after the invasion of Ukraine."""
    rows = []
    for spec, window in DID_WINDOWS.items():
        base = static_did(panel, fuel, outcome, donors, window)
        result = static_did(panel, fuel, outcome, donors, window, exclude=MARCH_2022)
        atts = result["att_treatment"], base["att_treatment"]
        row = _comparison("march_2022", f"did_{spec}", "without_march", fuel, outcome, *atts)
        rows.append(row | {"n_weeks_pre": result["n_weeks_pre"]})
    return pd.DataFrame(rows)


def reduced_pool(
    panel: pd.DataFrame,
    fuel: str,
    outcome: str,
    donors: Sequence[str],
    reduced: Sequence[str],
    variation: str,
) -> pd.DataFrame:
    """Demeaned SCM and both DiD models on ``reduced`` instead of ``donors``."""

    def estimates(pool: Sequence[str]) -> dict[str, float]:
        fit = fit_synthetic_control(wide_prices(panel, fuel, outcome, pool), VARIANT)
        did = {
            f"did_{spec}": static_did(panel, fuel, outcome, pool, window)["att_treatment"]
            for spec, window in DID_WINDOWS.items()
        }
        return {"scm_demeaned": fit.mean_gap(TREATMENT_PERIOD)} | did

    base, changed = estimates(donors), estimates(reduced)
    return pd.DataFrame(
        _comparison("donor_anomaly", name, variation, fuel, outcome, changed[name], base[name])
        for name in base
    )
