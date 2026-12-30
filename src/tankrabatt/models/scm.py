"""Synthetic control: a weighted average of donors that tracked Germany before the cut.

``classic`` matches price levels. ``demeaned`` matches movements around each country's own
pre-period mean and then adds Germany's mean back, so a constant difference in taxes or
margins does not distort the weights (Doudchenko and Imbens 2016; Ferman and Pinto 2021).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from tankrabatt.config import (
    POST_PERIOD,
    PRE_PERIOD,
    SPRING_2022,
    TREATED,
    TREATMENT_PERIOD,
)
from tankrabatt.models.common import in_window, pass_through_pct, wide_prices

VARIANTS = ("classic", "demeaned")
WEIGHT_SUM_TOLERANCE = 1e-8
_ZERO_WEIGHT = 1e-9
# Upper bound on the avoidable part of the scaled loss; see ``optimality_gap``.
_MAX_OPTIMALITY_GAP = 1e-7


class OptimizationError(RuntimeError):
    """The weight problem was not solved to the required accuracy."""


@dataclass(frozen=True)
class SyntheticControl:
    weights: pd.Series
    actual: pd.Series
    synthetic: pd.Series
    optimality_gap: float

    @property
    def gap(self) -> pd.Series:
        return self.actual - self.synthetic

    def mean_gap(self, window: tuple) -> float:
        return float(self.gap[in_window(self.gap.index, window)].mean())

    def rmspe(self, window: tuple) -> float:
        gap = self.gap[in_window(self.gap.index, window)]
        return float(np.sqrt((gap**2).mean()))


def solve_weights(target: np.ndarray, donors: np.ndarray) -> tuple[np.ndarray, float]:
    """Weights w >= 0 with sum(w) = 1 that minimise the mean squared error of donors @ w.

    The problem is convex, so any local optimum is global. This is verified rather than
    trusted: for a gradient g, max_j g'(w - e_j) bounds the distance to the minimum from
    above. The bound is returned relative to the variance of the target.
    """
    n_weeks, n_donors = donors.shape
    scale = target.std()
    if scale == 0:
        raise OptimizationError("The target series does not vary")
    a, b = donors / scale, target / scale

    def loss(w: np.ndarray) -> float:
        return float(((a @ w - b) ** 2).mean())

    def gradient(w: np.ndarray) -> np.ndarray:
        return 2 * a.T @ (a @ w - b) / n_weeks

    vertices = np.eye(n_donors)
    best_match = vertices[int(np.argmin([loss(v) for v in vertices]))]
    candidates = []
    for start in (np.full(n_donors, 1 / n_donors), best_match):
        result = minimize(
            loss,
            start,
            jac=gradient,
            method="SLSQP",
            bounds=[(0.0, 1.0)] * n_donors,
            constraints={
                "type": "eq",
                "fun": lambda w: w.sum() - 1,
                "jac": lambda w: np.ones_like(w),
            },
            options={"ftol": 1e-15, "maxiter": 2000},
        )
        w = np.where(result.x < _ZERO_WEIGHT, 0.0, result.x)
        candidates.append(w / w.sum())
    weights = min(candidates, key=loss)

    g = gradient(weights)
    optimality_gap = float(g @ weights - g.min())
    if not np.isfinite(weights).all() or (weights < 0).any():
        raise OptimizationError("Weights are negative or not finite")
    if abs(weights.sum() - 1) > WEIGHT_SUM_TOLERANCE:
        raise OptimizationError(f"Weights sum to {weights.sum()}")
    if optimality_gap > _MAX_OPTIMALITY_GAP:
        raise OptimizationError(f"Not at the optimum: gap {optimality_gap:.2e}")
    return weights, optimality_gap


def fit_synthetic_control(
    wide: pd.DataFrame,
    variant: str,
    treated: str = TREATED,
    pre_period: tuple[date, date] = PRE_PERIOD,
) -> SyntheticControl:
    """Fit on ``pre_period`` and project over every week in ``wide``.

    All columns other than ``treated`` are donors. Placebo tests pass another country or
    another period; everything else uses the defaults.
    """
    if variant not in VARIANTS:
        raise ValueError(f"Unknown variant {variant!r}")
    actual, donors = wide[treated], wide.drop(columns=treated)
    pre = in_window(wide.index, pre_period)
    if variant == "demeaned":
        target_level, donor_levels = actual[pre].mean(), donors[pre].mean()
    else:
        target_level, donor_levels = 0.0, 0.0
    target, matched = actual - target_level, donors - donor_levels

    w, optimality_gap = solve_weights(target[pre].to_numpy(), matched[pre].to_numpy())
    weights = pd.Series(w, index=donors.columns, name="weight")
    return SyntheticControl(weights, actual, matched @ weights + target_level, optimality_gap)


def hull_diagnostics(wide: pd.DataFrame) -> dict[str, float]:
    """Could any weighted average of donors reach Germany's pre-period prices?

    ``hull_share`` compares levels, which is what classic SCM needs. ``hull_share_demeaned``
    compares deviations from pre-period means, which is what the demeaned variant needs.
    """
    pre = wide[in_window(wide.index, PRE_PERIOD)]

    def share_inside(table: pd.DataFrame) -> float:
        donors, germany = table.drop(columns=TREATED), table[TREATED]
        inside = (germany > donors.min(axis=1)) & (germany < donors.max(axis=1))
        return float(inside.mean())

    means = pre.mean()
    return {
        "hull_share": share_inside(pre),
        "hull_share_demeaned": share_inside(pre - means),
        "pre_mean_germany": means[TREATED],
        # 1 = Germany is the most expensive country, n_donors + 1 = the cheapest.
        "pre_mean_rank": int((means.drop(TREATED) > means[TREATED]).sum()) + 1,
    }


def run_scm(
    panel: pd.DataFrame, fuel: str, outcome: str, donors: Sequence[str], variant: str
) -> tuple[dict[str, object], SyntheticControl]:
    wide = wide_prices(panel, fuel, outcome, donors)
    fit = fit_synthetic_control(wide, variant)
    att = fit.mean_gap(TREATMENT_PERIOD)
    summary = {
        "att_treatment": att,
        "pass_through_pct": pass_through_pct(att, fuel, outcome),
        "att_post": fit.mean_gap(POST_PERIOD),
        "rmspe_pre": fit.rmspe(PRE_PERIOD),
        "rmspe_spring_2022": fit.rmspe(SPRING_2022),
        "mean_gap_spring_2022": fit.mean_gap(SPRING_2022),
        **hull_diagnostics(wide),
        "n_donors": len(donors),
        "n_active_donors": int((fit.weights > 0).sum()),
        "optimality_gap": fit.optimality_gap,
    }
    return summary, fit
