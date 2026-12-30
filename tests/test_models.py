"""The estimators must recover effects that were built into artificial panels."""

import numpy as np
import pandas as pd
import pytest

from tankrabatt.config import (
    DID_WINDOWS,
    DONOR_POOLS,
    EU27,
    OUTCOMES,
    POST_PERIOD,
    PRE_PERIOD,
    STATUTORY_CUT_EUR_L,
    TREATMENT_PERIOD,
    VAT_RATE_DE,
)
from tankrabatt.models.common import (
    add_identity_gap,
    in_window,
    pass_through_pct,
    wide_prices,
)
from tankrabatt.models.did import event_study, static_did
from tankrabatt.models.dynamics import on_off_dynamics
from tankrabatt.models.scm import (
    VARIANTS,
    OptimizationError,
    fit_synthetic_control,
    run_scm,
    solve_weights,
)

DATES = pd.date_range("2021-01-11", "2023-06-26", freq="7D", name="date")
TREATED_WEEKS = in_window(DATES, TREATMENT_PERIOD)
FUEL = "petrol_95"
WITH_TAX, EX_TAX = OUTCOMES
DONORS = DONOR_POOLS["clean_10"]
TRUE_WEIGHTS = {"AT": 0.5, "FI": 0.3, "GR": 0.2}


def to_panel(with_tax: pd.DataFrame, ex_tax: pd.DataFrame | None = None) -> pd.DataFrame:
    tables = {WITH_TAX: with_tax, EX_TAX: with_tax if ex_tax is None else ex_tax}
    columns = {name: table.melt(ignore_index=False)["value"] for name, table in tables.items()}
    long = with_tax.melt(ignore_index=False, var_name="country_code")[["country_code"]]
    return long.assign(fuel=FUEL, **columns).reset_index()


def parallel_prices(donors=DONORS, noise: float = 0.0) -> pd.DataFrame:
    """Every country follows the same path from a different level."""
    rng = np.random.default_rng(0)
    path = 1.5 + 0.3 * np.sin(np.arange(len(DATES)) / 9)
    countries = ["DE", *donors]
    levels = np.linspace(-0.2, 0.2, len(countries))
    prices = path[:, None] + levels + noise * rng.standard_normal((len(DATES), len(countries)))
    return pd.DataFrame(prices, index=DATES, columns=countries)


def mixture_prices(level_shift: float = 0.0) -> pd.DataFrame:
    """Donors follow separate random walks and Germany is a known mixture of three."""
    rng = np.random.default_rng(1)
    walks = 1.5 + 0.02 * rng.standard_normal((len(DATES), len(DONORS))).cumsum(axis=0)
    donors = pd.DataFrame(walks, index=DATES, columns=DONORS)
    germany = sum(share * donors[c] for c, share in TRUE_WEIGHTS.items()) + level_shift
    return pd.concat([germany.rename("DE"), donors], axis=1)


def with_effect(prices: pd.DataFrame, effect: float) -> pd.DataFrame:
    return prices.assign(DE=prices["DE"] + effect * TREATED_WEEKS)


# --- Difference-in-differences --------------------------------------------------------------


@pytest.mark.parametrize("effect", [-0.35, 0.0])
@pytest.mark.parametrize("window", DID_WINDOWS.values(), ids=DID_WINDOWS)
def test_static_did_recovers_the_effect(effect, window):
    # A trace of noise keeps the residual variance, and with it the standard errors, defined.
    panel = to_panel(with_effect(parallel_prices(noise=1e-7), effect))
    result = static_did(panel, FUEL, WITH_TAX, DONORS, window)
    assert result["att_treatment"] == pytest.approx(effect, abs=1e-6)
    assert result["att_post"] == pytest.approx(0.0, abs=1e-6)


def test_static_did_equals_the_difference_of_mean_changes():
    prices = parallel_prices(noise=0.02)
    window = DID_WINDOWS["static_2022"]
    result = static_did(to_panel(prices), FUEL, WITH_TAX, DONORS, window)
    difference = prices["DE"] - prices[list(DONORS)].mean(axis=1)
    in_sample = in_window(DATES, window)
    before = in_sample & in_window(DATES, PRE_PERIOD)
    expected = difference[TREATED_WEEKS].mean() - difference[before].mean()
    assert result["att_treatment"] == pytest.approx(expected, abs=1e-10)


def test_shifts_in_2023_do_not_leak_into_the_post_expiry_effect():
    prices = parallel_prices()
    prices.loc[prices.index > pd.Timestamp(POST_PERIOD[1]), "DE"] += 0.5
    result = static_did(to_panel(prices), FUEL, WITH_TAX, DONORS, DID_WINDOWS["static_full"])
    assert result["att_treatment"] == pytest.approx(0.0, abs=1e-9)
    assert result["att_post"] == pytest.approx(0.0, abs=1e-9)
    assert result["att_2023"] == pytest.approx(0.5)


@pytest.mark.parametrize("effect", [-0.35, 0.0])
def test_event_study_recovers_the_weekly_path(effect):
    panel = to_panel(with_effect(parallel_prices(noise=1e-5), effect))
    table, summary = event_study(panel, FUEL, WITH_TAX, DONORS)
    beta = table.set_index("week_rel")["beta"]
    assert list(beta.index) == list(range(-20, 17))
    assert beta[-1] == 0.0
    assert beta.loc[-20:-1].to_numpy() == pytest.approx(0.0, abs=1e-4)
    assert beta.loc[0:12].to_numpy() == pytest.approx(effect, abs=1e-4)
    assert beta.loc[13:16].to_numpy() == pytest.approx(0.0, abs=1e-4)
    assert summary["att_treatment"] == pytest.approx(effect, abs=1e-4)


def test_joint_wald_test_is_refused_when_there_are_too_few_donors():
    panel = to_panel(parallel_prices(noise=0.02))
    _, summary = event_study(panel, FUEL, WITH_TAX, DONORS)
    assert summary["pre_12w_wald_rank"] == len(DONORS) - 1
    assert np.isnan(summary["pre_12w_wald_p"])
    assert "not computable" in summary["pre_12w_wald_status"]
    assert 0 <= summary["pre_12w_f_p"] <= 1

    many = DONOR_POOLS["eu_naive_25"]
    _, summary = event_study(to_panel(parallel_prices(many, noise=0.02)), FUEL, WITH_TAX, many)
    assert summary["pre_12w_wald_status"] == "computed"
    assert 0 <= summary["pre_12w_wald_p"] <= 1


def test_diverging_pre_trend_is_detected():
    prices = parallel_prices(noise=0.005)
    prices["DE"] += 0.01 * np.arange(len(DATES))
    _, summary = event_study(to_panel(prices), FUEL, WITH_TAX, DONORS)
    assert summary["pre_20w_f_p"] < 0.001
    assert summary["pre_20w_max_abs"] == pytest.approx(0.19, abs=0.03)


# --- Synthetic control ----------------------------------------------------------------------


@pytest.mark.parametrize("effect", [-0.35, 0.0])
@pytest.mark.parametrize("variant", VARIANTS)
def test_scm_recovers_effect_and_weights(effect, variant):
    panel = to_panel(with_effect(mixture_prices(), effect))
    summary, fit = run_scm(panel, FUEL, WITH_TAX, DONORS, variant)
    assert summary["att_treatment"] == pytest.approx(effect, abs=1e-5)
    assert summary["att_post"] == pytest.approx(0.0, abs=1e-5)
    assert summary["rmspe_pre"] < 1e-5
    for country, weight in fit.weights.items():
        assert weight == pytest.approx(TRUE_WEIGHTS.get(country, 0.0), abs=1e-4)


@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.parametrize("seed", range(5))
def test_weights_are_valid_and_optimal(variant, seed):
    rng = np.random.default_rng(seed)
    noise = 0.05 * rng.standard_normal((len(DATES), len(DONORS) + 1))
    prices = mixture_prices(level_shift=0.1) + noise
    fit = fit_synthetic_control(prices, variant)
    assert (fit.weights >= 0).all()
    assert fit.weights.sum() == pytest.approx(1.0, abs=1e-8)

    pre = in_window(DATES, PRE_PERIOD)
    donors, target = prices.loc[pre, list(DONORS)], prices.loc[pre, "DE"]
    if variant == "demeaned":
        donors, target = donors - donors.mean(), target - target.mean()
    best = ((donors @ fit.weights - target) ** 2).mean()
    for w in rng.dirichlet(np.ones(len(DONORS)) * 0.3, size=500):
        assert ((donors @ w - target) ** 2).mean() >= best - 1e-10


def test_demeaned_scm_handles_a_level_outside_the_donor_range():
    panel = to_panel(with_effect(mixture_prices(level_shift=1.0), -0.35))
    classic, _ = run_scm(panel, FUEL, WITH_TAX, DONORS, "classic")
    demeaned, fit = run_scm(panel, FUEL, WITH_TAX, DONORS, "demeaned")

    assert classic["hull_share"] == 0.0
    assert classic["pre_mean_rank"] == 1
    assert classic["rmspe_pre"] > 0.5
    assert abs(classic["att_treatment"] + 0.35) > 0.3

    assert demeaned["rmspe_pre"] < 1e-5
    assert demeaned["att_treatment"] == pytest.approx(-0.35, abs=1e-5)
    assert fit.weights["AT"] == pytest.approx(TRUE_WEIGHTS["AT"], abs=1e-4)


def test_constant_target_is_rejected():
    with pytest.raises(OptimizationError, match="does not vary"):
        solve_weights(np.ones(5), np.random.default_rng(0).random((5, 3)))


# --- Pass-through accounting ----------------------------------------------------------------


def test_pass_through_benchmarks():
    for fuel, cut in STATUTORY_CUT_EUR_L.items():
        assert pass_through_pct(-cut, fuel, WITH_TAX) == pytest.approx(100)
        assert pass_through_pct(0.0, fuel, WITH_TAX) == pytest.approx(0)
        assert pass_through_pct(0.0, fuel, EX_TAX) == pytest.approx(100)
        # Sellers keep everything when the pre-tax price rises by the net-of-VAT cut.
        assert pass_through_pct(cut / (1 + VAT_RATE_DE), fuel, EX_TAX) == pytest.approx(0)


@pytest.mark.parametrize("margin", [0.0, 0.05])
def test_both_outcomes_imply_the_same_pass_through(margin):
    """Holds exactly when all countries share Germany's VAT rate."""
    ex_tax = with_effect(parallel_prices() - 0.7, margin)
    excise = pd.DataFrame(0.6, index=ex_tax.index, columns=ex_tax.columns)
    excise.loc[TREATED_WEEKS, "DE"] -= STATUTORY_CUT_EUR_L[FUEL] / (1 + VAT_RATE_DE)
    panel = to_panel((ex_tax + excise) * (1 + VAT_RATE_DE), ex_tax)

    rows = []
    for outcome in OUTCOMES:
        result = static_did(panel, FUEL, outcome, DONORS, DID_WINDOWS["static_2022"])
        rows.append({"fuel": FUEL, "outcome": outcome, **result})
    summary = add_identity_gap(pd.DataFrame(rows), ["fuel"]).set_index("outcome")

    assert summary.loc[EX_TAX, "att_treatment"] == pytest.approx(margin, abs=1e-9)
    expected = 100 * (1 - (1 + VAT_RATE_DE) * margin / STATUTORY_CUT_EUR_L[FUEL])
    assert summary["pass_through_pct"].to_numpy() == pytest.approx(expected)
    assert summary["identity_gap_eur_l"].to_numpy() == pytest.approx(0.0, abs=1e-9)


# --- On-off dynamics ------------------------------------------------------------------------


def test_symmetric_and_asymmetric_adjustment():
    cut = STATUTORY_CUT_EUR_L[FUEL]
    gap = pd.Series(-cut * TREATED_WEEKS, index=DATES)
    table = on_off_dynamics(gap, FUEL, WITH_TAX).set_index("metric")
    assert table.loc["entry_w1", "pct_of_cut"] == pytest.approx(-100)
    assert table.loc["expiry_w1", "pct_of_cut"] == pytest.approx(100)
    assert table.loc["asymmetry_w1", "value_eur_l"] == pytest.approx(0.0)
    assert table.loc["jun_aug", "n_weeks"] == 13

    gap["2022-06-06"] = -cut / 2  # falls slowly, still jumps back at once
    table = on_off_dynamics(gap, FUEL, WITH_TAX).set_index("metric")
    assert table.loc["asymmetry_w1", "value_eur_l"] == pytest.approx(cut / 2)


def test_asymmetry_is_not_reported_for_pre_tax_prices():
    table = on_off_dynamics(pd.Series(0.0, index=DATES), FUEL, EX_TAX)
    assert "asymmetry" not in set(table["kind"])
    assert table["pct_of_cut"].isna().all()


# --- Inputs ---------------------------------------------------------------------------------


def test_donor_pools():
    assert {name: len(pool) for name, pool in DONOR_POOLS.items()} == {
        "clean_10": 10,
        "clean_strict_6": 6,
        "clean_eurozone_7": 7,
        "eu_naive_25": 25,
    }
    for pool in DONOR_POOLS.values():
        assert "DE" not in pool
        assert set(pool) <= set(EU27)
    assert set(DONOR_POOLS["clean_eurozone_7"]) < set(DONOR_POOLS["clean_10"])
    dropped = set(DONOR_POOLS["clean_10"]) - set(DONOR_POOLS["clean_strict_6"])
    assert dropped == {"AT", "BG", "GR", "RO"}


def test_incomplete_input_is_rejected():
    panel = to_panel(parallel_prices())
    with pytest.raises(ValueError, match="Missing"):
        wide_prices(panel.drop(index=3), FUEL, WITH_TAX, DONORS)
    with pytest.raises(ValueError, match="not in the panel: FR"):
        wide_prices(panel, FUEL, WITH_TAX, ["AT", "FR"])
    with pytest.raises(ValueError, match="own donor"):
        wide_prices(panel, FUEL, WITH_TAX, ["AT", "DE"])
