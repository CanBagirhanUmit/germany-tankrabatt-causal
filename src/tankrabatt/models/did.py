"""Two-way fixed-effects difference-in-differences and the weekly event study.

Inference caveat
----------------
Germany is the only treated country and there are 6 to 25 donors. Germany's interaction terms
absorb its average residual in every period, so its own score is zero and the clustered
variance only reflects how much the *donors* differ from each other. Germany's idiosyncratic
shocks are not in it at all (Conley and Taber 2011). The standard errors are therefore too
small and serve as a description; formal p-values have to come from placebo inference.

The same algebra limits the pre-trend test. A clustered covariance matrix estimated from J
donors has rank J - 1 at most, so a joint Wald test of more leads than that does not exist.
``wald_status`` says so instead of returning a number from a pseudo-inverse. The classical F
test is always defined, but it assumes errors that are independent across weeks. Prices are
strongly autocorrelated, so it rejects too often.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from tankrabatt.config import (
    EVENT_REFERENCE_WEEK,
    EVENT_WEEKS,
    POST_PERIOD,
    PRETREND_LEADS,
    TREATED,
    TREATMENT_PERIOD,
)
from tankrabatt.models.common import in_window, pass_through_pct, wide_prices
from tankrabatt.panel import assign_week_rel

INFERENCE_NOTE = "descriptive: 1 treated unit, clustered SE omits its own shocks"
_RANK_TOLERANCE = 1e-10


def _fit_twfe(wide: pd.DataFrame, terms: dict[str, np.ndarray]):
    """OLS with country and week effects plus Germany x ``terms`` (one flag per week).

    Returns the clustered and the classical fit. Both have identical coefficients.
    """
    n_weeks, n_countries = wide.shape
    y = wide.to_numpy().ravel(order="F")
    country = np.repeat(np.arange(n_countries), n_weeks)
    week = np.tile(np.arange(n_weeks), n_countries)
    is_treated = np.repeat(wide.columns == TREATED, n_weeks)

    interactions = [is_treated * np.tile(flag, n_countries) for flag in terms.values()]
    country_effects = (country[:, None] == np.arange(n_countries)).astype(float)
    week_effects = (week[:, None] == np.arange(1, n_weeks)).astype(float)
    design = pd.DataFrame(np.column_stack([*interactions, country_effects, week_effects]))
    design.columns = [
        *terms,
        *(f"country_{c}" for c in wide.columns),
        *(f"week_{i}" for i in range(1, n_weeks)),
    ]
    model = sm.OLS(y, design.astype(float))
    clustered = model.fit(cov_type="cluster", cov_kwds={"groups": country}, use_t=True)
    return clustered, model.fit()


def static_did(
    panel: pd.DataFrame,
    fuel: str,
    outcome: str,
    donors: Sequence[str],
    window: tuple[date, date],
    exclude: tuple[date, date] | None = None,
) -> dict[str, object]:
    """ATT during the cut and in September-December 2022, both relative to the pre-period.

    ``exclude`` removes weeks from the sample, for example a price spike in the baseline.

    Weeks after December 2022, if any, get their own term. Without it they would either be
    averaged into the post-expiry effect or, worse, into the baseline.
    """
    wide = wide_prices(panel, fuel, outcome, donors)
    wide = wide[in_window(wide.index, window)]
    if exclude is not None:
        wide = wide[~in_window(wide.index, exclude)]
    terms = {
        "treatment": in_window(wide.index, TREATMENT_PERIOD),
        "post": in_window(wide.index, POST_PERIOD),
    }
    later = np.asarray(wide.index > pd.Timestamp(POST_PERIOD[1]))
    if later.any():
        terms["later"] = later
    fit, _ = _fit_twfe(wide, terms)
    att = fit.params["treatment"]
    return {
        "att_treatment": att,
        "se_treatment": fit.bse["treatment"],
        "att_post": fit.params["post"],
        "se_post": fit.bse["post"],
        "att_2023": fit.params.get("later", np.nan),
        "pass_through_pct": pass_through_pct(att, fuel, outcome),
        "n_clusters": wide.shape[1],
        "n_weeks_pre": int((wide.index < pd.Timestamp(TREATMENT_PERIOD[0])).sum()),
        "n_obs": wide.size,
        "inference": INFERENCE_NOTE,
    }


def _pretrend_tests(clustered, classical, leads: dict[int, str], n_clusters: int) -> dict:
    names = list(leads.values())
    beta = clustered.params[names].to_numpy()
    q = len(names)
    out = {"max_abs": np.abs(beta).max(), "n_leads": q}

    f_test = classical.f_test(np.eye(len(classical.params))[classical.params.index.isin(names)])
    out |= {"f_stat": float(f_test.fvalue), "f_p": float(f_test.pvalue)}

    cov = clustered.cov_params().loc[names, names].to_numpy()
    eigenvalues = np.linalg.eigvalsh(cov)
    rank = int((eigenvalues > _RANK_TOLERANCE * eigenvalues.max()).sum())
    out |= {"wald_rank": rank, "wald_f": np.nan, "wald_p": np.nan}
    if rank < q:
        out["wald_status"] = f"not computable: covariance rank {rank} < {q} leads"
    else:
        wald_f = float(beta @ np.linalg.solve(cov, beta)) / q
        out |= {
            "wald_f": wald_f,
            "wald_p": float(stats.f.sf(wald_f, q, n_clusters - 1)),
            "wald_status": "computed",
        }
    return out


def event_study(
    panel: pd.DataFrame, fuel: str, outcome: str, donors: Sequence[str]
) -> tuple[pd.DataFrame, dict[str, object]]:
    """Weekly effects relative to the last bulletin before the cut, and pre-trend checks.

    ``att_treatment`` and ``att_post`` in the summary average the weekly coefficients. They
    use one single week as the baseline, unlike the static model. The window ends in
    September, so ``att_post`` covers that month only.
    """
    wide = wide_prices(panel, fuel, outcome, donors)
    weeks = assign_week_rel(wide.index.to_series()).to_numpy()
    keep = (weeks >= EVENT_WEEKS[0]) & (weeks <= EVENT_WEEKS[1])
    wide, weeks = wide[keep], weeks[keep]
    if EVENT_REFERENCE_WEEK not in weeks:
        raise ValueError(f"Reference week {EVENT_REFERENCE_WEEK} is not in the panel")

    names = {int(k): f"k={k}" for k in weeks if k != EVENT_REFERENCE_WEEK}
    clustered, classical = _fit_twfe(wide, {name: weeks == k for k, name in names.items()})

    table = pd.DataFrame({"week_rel": weeks, "date": wide.index})
    term = table["week_rel"].map(names)
    # The reference week is zero by construction and has no sampling error.
    table["beta"] = term.map(clustered.params).fillna(0.0)
    table["se"] = term.map(clustered.bse).fillna(0.0)
    margin = stats.t.ppf(0.975, wide.shape[1] - 1) * table["se"]
    table["ci_low"], table["ci_high"] = table["beta"] - margin, table["beta"] + margin
    table["is_reference"] = table["week_rel"] == EVENT_REFERENCE_WEEK

    def average(window: tuple[date, date]) -> tuple[float, float]:
        inside = in_window(wide.index, window)
        weights = clustered.params.index.isin([names[int(k)] for k in weeks[inside]]) / inside.sum()
        variance = weights @ clustered.cov_params().to_numpy() @ weights
        return float(weights @ clustered.params), float(np.sqrt(variance))

    att, se = average(TREATMENT_PERIOD)
    att_post, se_post = average(POST_PERIOD)
    summary = {
        "att_treatment": att,
        "se_treatment": se,
        "att_post": att_post,
        "se_post": se_post,
        "pass_through_pct": pass_through_pct(att, fuel, outcome),
        "n_clusters": wide.shape[1],
        "n_weeks_pre": int((weeks < 0).sum()),
        "n_obs": wide.size,
        "inference": INFERENCE_NOTE,
    }
    for label, (first, last) in PRETREND_LEADS.items():
        leads = {k: name for k, name in names.items() if first <= k <= last}
        tests = _pretrend_tests(clustered, classical, leads, wide.shape[1])
        summary |= {f"pre_{label}_{key}": value for key, value in tests.items()}
    return table, summary
