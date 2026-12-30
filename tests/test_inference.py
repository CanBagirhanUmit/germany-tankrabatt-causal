"""Placebo tests, robustness checks and figures on artificial panels with known effects."""

import warnings

import numpy as np
import pandas as pd
import pytest
from matplotlib import pyplot as plt
from matplotlib.figure import Figure

from tankrabatt import plotting
from tankrabatt.config import (
    DID_WINDOWS,
    DONOR_POOLS,
    FAKE_TREATMENT_PERIOD,
    FUELS,
    MARCH_2022,
    OUTCOMES,
    PRE_PERIOD,
    PRIMARY_POOLS,
    STATUTORY_CUT_EUR_L,
    STRICT_POOL_NO_EE,
    TREATMENT_PERIOD,
    VAT_RATE_DE,
)
from tankrabatt.models.common import in_window, label, wide_prices
from tankrabatt.models.did import event_study, static_did
from tankrabatt.models.inference import (
    NO_DROP,
    equal_weight_gap,
    fake_pass_through_pct,
    leave_one_out,
    march_exclusion,
    permutation_test,
    placebo_fits,
    placebo_in_space,
    placebo_in_time,
    reduced_pool,
    rhine_split,
)
from tankrabatt.models.scm import fit_synthetic_control, run_scm

DATES = pd.date_range("2021-01-11", "2023-06-26", freq="7D", name="date")
TREATED_WEEKS = in_window(DATES, TREATMENT_PERIOD)
FUEL = "petrol_95"
WITH_TAX, EX_TAX = OUTCOMES
DONORS = DONOR_POOLS["clean_10"]
CUT = STATUTORY_CUT_EUR_L[FUEL]


def prices(effect: float = 0.0, noise: float = 0.01) -> pd.DataFrame:
    """Countries share a smooth path and differ by level and noise; Germany gets the effect."""
    rng = np.random.default_rng(3)
    path = 1.5 + 0.3 * np.sin(np.arange(len(DATES)) / 9)
    columns = ["DE", *DONORS]
    values = path[:, None] + np.linspace(-0.2, 0.2, len(columns))
    values = values + noise * rng.standard_normal((len(DATES), len(columns)))
    table = pd.DataFrame(values, index=DATES, columns=columns)
    table["DE"] += effect * TREATED_WEEKS
    return table


def to_panel(table: pd.DataFrame) -> pd.DataFrame:
    """The same prices for both fuels and both outcomes."""
    long = table.melt(ignore_index=False, var_name="country_code", value_name=WITH_TAX)
    long[EX_TAX] = long[WITH_TAX]
    return pd.concat([long.assign(fuel=fuel) for fuel in FUELS]).reset_index()


# --- In-space placebos ----------------------------------------------------------------------


@pytest.mark.parametrize("pool", PRIMARY_POOLS)
def test_injected_shock_ranks_first_with_the_smallest_possible_p_value(pool):
    donors = DONOR_POOLS[pool]
    units, _ = placebo_in_space(to_panel(prices(-CUT)), FUEL, WITH_TAX, donors)
    n_units = len(donors) + 1
    assert len(units) == n_units
    assert units["unit"].iloc[0] == "DE"
    germany = units.set_index("unit").loc["DE"]
    assert germany["rmspe_ratio"] == units["rmspe_ratio"].max()
    assert germany["treat_att"] == pytest.approx(-CUT, abs=0.02)
    for side in ("two_sided", "one_sided"):
        assert germany[f"rank_{side}"] == 1
        assert germany[f"p_{side}"] == germany["p_min"] == 1 / n_units
    assert units.loc[units["unit"] != "DE", "p_two_sided"].isna().all()


def test_germany_is_never_a_donor_for_a_placebo():
    table = prices(-CUT)
    fits = placebo_fits(wide_prices(to_panel(table), FUEL, WITH_TAX, DONORS))
    assert set(fits["DE"].weights.index) == set(DONORS)
    for country in DONORS:
        assert set(fits[country].weights.index) == set(DONORS) - {country}

    # Changing Germany's prices must therefore leave every placebo untouched.
    other = placebo_fits(wide_prices(to_panel(prices(+1.0)), FUEL, WITH_TAX, DONORS))
    for country in DONORS:
        pd.testing.assert_series_equal(fits[country].gap, other[country].gap)


def test_one_sided_test_ignores_effects_in_the_wrong_direction():
    units, _ = placebo_in_space(to_panel(prices(+CUT)), FUEL, WITH_TAX, DONORS)
    germany = units.set_index("unit").loc["DE"]
    assert germany["rank_two_sided"] == 1
    assert germany["rank_one_sided"] == len(DONORS) + 1
    # For pre-tax prices the alternative is a rise.
    units, _ = placebo_in_space(to_panel(prices(+CUT)), FUEL, EX_TAX, DONORS)
    assert units.set_index("unit").loc["DE", "rank_one_sided"] == 1


def test_filter_drops_only_badly_fitting_placebos():
    table = prices(-CUT)
    table["GR"] += 0.3 * np.cos(np.arange(len(DATES)))
    units, _ = placebo_in_space(to_panel(table), FUEL, WITH_TAX, DONORS)
    units = units.set_index("unit")
    assert list(units.index[~units["kept_by_filter"]]) == ["GR"]
    assert units.loc["GR", "pre_rmspe"] > 2 * units.loc["DE", "pre_rmspe"]
    assert pd.isna(units.loc["GR", "rank_two_sided_filtered"])
    assert units.loc["DE", ["n_units", "n_units_filtered"]].tolist() == [11, 10]
    assert units.loc["DE", "p_two_sided"] == pytest.approx(1 / 11)
    assert units.loc["DE", "p_two_sided_filtered"] == pytest.approx(1 / 10)


def test_ties_count_against_the_treated_unit():
    test = permutation_test(pd.Series({"DE": 2.0, "AT": 2.0, "FI": 1.0, "SK": 3.0}))
    assert (test["rank"], test["p"], test["p_min"]) == (3, 0.75, 0.25)
    with pytest.raises(ValueError, match="missing"):
        permutation_test(pd.Series({"DE": 1.0, "AT": np.nan}))


# --- In-time placebo ------------------------------------------------------------------------


@pytest.mark.parametrize("outcome", OUTCOMES)
def test_in_time_placebo_finds_nothing_without_a_shock(outcome):
    # The real cut in 2022 is present but lies outside the placebo sample.
    result = placebo_in_time(to_panel(prices(-CUT, noise=0.002)), FUEL, outcome, DONORS)
    assert result["fake_att"] == pytest.approx(0.0, abs=0.003)
    assert result["fake_pass_through_pct"] == pytest.approx(0.0, abs=1.0)
    assert (result["n_weeks_pre"], result["n_weeks_fake"]) == (21, 13)


def test_in_time_placebo_would_detect_a_shock():
    table = prices(noise=0.002)
    table.loc[in_window(DATES, FAKE_TREATMENT_PERIOD), "DE"] -= 0.1
    result = placebo_in_time(to_panel(table), FUEL, WITH_TAX, DONORS)
    assert result["fake_att"] == pytest.approx(-0.1, abs=0.005)
    assert result["rmspe_ratio"] > 10


def test_no_effect_means_zero_pass_through_when_no_tax_was_cut():
    assert fake_pass_through_pct(0.0, FUEL, WITH_TAX) == 0
    assert fake_pass_through_pct(0.0, FUEL, EX_TAX) == 0
    assert fake_pass_through_pct(-CUT / (1 + VAT_RATE_DE), FUEL, EX_TAX) == pytest.approx(100)


# --- Leave-one-out --------------------------------------------------------------------------


def test_leave_one_out_drops_each_donor_once():
    panel = to_panel(prices(-CUT))
    table = leave_one_out(panel, FUEL, WITH_TAX, DONORS)
    for _, rows in table.groupby("estimator"):
        assert rows["dropped"].tolist() == [NO_DROP, *DONORS]
        assert rows["n_donors"].tolist() == [10] + [9] * 10
        assert rows["att_shift"].iloc[0] == 0
    scm = table[table["estimator"] == "scm_demeaned"].set_index("dropped")
    did = table[table["estimator"] == "did_static_full"].set_index("dropped")
    for country in DONORS:
        kept = [c for c in DONORS if c != country]
        assert country not in scm.loc[country, "top_weights"]
        summary, fit = run_scm(panel, FUEL, WITH_TAX, kept, "demeaned")
        assert country not in fit.weights.index
        assert (fit.weights >= 0).all()
        assert fit.weights.sum() == pytest.approx(1.0, abs=1e-8)
        assert scm.loc[country, "att"] == pytest.approx(summary["att_treatment"])
        assert scm.loc[country, "pre_rmspe"] == pytest.approx(summary["rmspe_pre"])
        expected = static_did(panel, FUEL, WITH_TAX, kept, DID_WINDOWS["static_full"])
        assert did.loc[country, "att"] == pytest.approx(expected["att_treatment"])


def test_equal_weight_gap_reproduces_the_full_sample_did():
    panel = to_panel(prices(-CUT))
    gap = equal_weight_gap(wide_prices(panel, FUEL, WITH_TAX, DONORS))
    did = static_did(panel, FUEL, WITH_TAX, DONORS, DID_WINDOWS["static_full"])
    assert gap[TREATED_WEEKS].mean() == pytest.approx(did["att_treatment"], abs=1e-10)


# --- Timing and anomalies -------------------------------------------------------------------


def test_rhine_split_separates_the_two_phases():
    table = prices(noise=0.001)
    table.loc["2022-06-06":"2022-07-25", "DE"] -= 0.30
    table.loc["2022-08-01":"2022-08-29", "DE"] -= 0.10
    split = rhine_split(to_panel(table), FUEL, WITH_TAX, DONORS).set_index("variation")
    assert split["att"].to_dict() == pytest.approx({"jun_jul": -0.30, "aug": -0.10}, abs=0.003)
    assert split["n_weeks_effect"].to_dict() == {"jun_jul": 8, "aug": 5}
    average = np.average(split["att"], weights=split["n_weeks_effect"])
    assert average == pytest.approx(split["baseline_att"].iloc[0], abs=1e-12)


def test_march_exclusion_removes_the_spike_from_the_baseline():
    table = prices(-CUT, noise=1e-5)
    march = in_window(DATES, MARCH_2022)
    table.loc[march, "DE"] += 0.2
    result = march_exclusion(to_panel(table), FUEL, WITH_TAX, DONORS).set_index("estimator")
    assert result["att"].to_numpy() == pytest.approx(-CUT, abs=1e-4)
    for spec, window in DID_WINDOWS.items():
        n_pre = int((in_window(DATES, window) & in_window(DATES, PRE_PERIOD)).sum())
        row = result.loc[f"did_{spec}"]
        assert row["n_weeks_pre"] == n_pre - march.sum()
        # The spike raises the baseline mean and so exaggerates the fall.
        assert row["att_shift"] == pytest.approx(0.2 * march.sum() / n_pre, abs=1e-4)


def test_estonia_check_compares_the_two_pools():
    assert set(DONOR_POOLS["clean_strict_6"]) - set(STRICT_POOL_NO_EE) == {"EE"}
    table = prices(-CUT, noise=0.001)
    table.loc["2022-07-25", "EE"] -= 0.25
    strict = DONOR_POOLS["clean_strict_6"]
    result = reduced_pool(to_panel(table), FUEL, WITH_TAX, strict, STRICT_POOL_NO_EE, "no_ee")
    result = result.set_index("estimator")
    assert result["att"].to_numpy() == pytest.approx(-CUT, abs=0.003)
    # One bad week out of 13 in one donor out of 6 biases DiD by 0.25 / 13 / 6.
    shift = result.loc["did_static_full", "att_shift"]
    assert shift == pytest.approx(-0.25 / 13 / 6, abs=0.002)


def test_fit_defaults_are_germany_and_the_main_pre_period():
    wide = wide_prices(to_panel(prices(-CUT)), FUEL, WITH_TAX, DONORS)
    default = fit_synthetic_control(wide, "demeaned")
    explicit = fit_synthetic_control(wide, "demeaned", treated="DE", pre_period=PRE_PERIOD)
    pd.testing.assert_series_equal(default.gap, explicit.gap)


# --- Figures --------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def figures() -> dict[str, Figure]:
    """All figures, drawn from tables in the layout that the scripts write."""
    panel = to_panel(prices(-0.3))
    pools = {name: DONOR_POOLS[name] for name in ("clean_10", "clean_strict_6")}
    scm, series, did, weekly, units, gaps, loo, checks = ([] for _ in range(8))
    for fuel in FUELS:
        for pool, donors in pools.items():
            ids = {"fuel": fuel, "outcome": WITH_TAX, "pool": pool}
            for variant in ("classic", "demeaned"):
                summary, fit = run_scm(panel, fuel, WITH_TAX, donors, variant)
                scm.append({**ids, "variant": variant, **summary})
                columns = {"actual": fit.actual, "synthetic": fit.synthetic, "gap": fit.gap}
                table = pd.DataFrame(columns).reset_index()
                series.append(label(table, **ids, variant=variant))
            for spec, window in DID_WINDOWS.items():
                result = static_did(panel, fuel, WITH_TAX, donors, window)
                did.append({**ids, "spec": spec, **result})
            weekly.append(label(event_study(panel, fuel, WITH_TAX, donors)[0], **ids))
            table, unit_gaps = placebo_in_space(panel, fuel, WITH_TAX, donors)
            units.append(label(table, **ids))
            gaps.append(label(unit_gaps, **ids))
            checks.append(label(rhine_split(panel, fuel, WITH_TAX, donors), **ids))
        ids = {"fuel": fuel, "outcome": WITH_TAX, "pool": "clean_10"}
        loo.append(label(leave_one_out(panel, fuel, WITH_TAX, DONORS), **ids))
    # The artificial panel has no other countries, so these pools borrow the numbers.
    scm, did = pd.DataFrame(scm), pd.DataFrame(did)
    scm = pd.concat([scm, scm[scm["pool"] == "clean_10"].assign(pool="clean_eurozone_7")])
    did = pd.concat([did, did[did["pool"] == "clean_10"].assign(pool="eu_naive_25")])
    series, weekly, units, gaps, loo, checks = (
        pd.concat(parts, ignore_index=True) for parts in (series, weekly, units, gaps, loo, checks)
    )
    specifications = plotting.pass_through_specifications(scm, did, loo, checks)
    assert len(specifications) == 20
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        return {
            "fig1": plotting.actual_vs_synthetic(series),
            "fig2": plotting.event_study_and_gap(series, weekly),
            "fig3": plotting.placebo_inference(units, gaps),
            "fig4": plotting.robustness_pass_through(specifications),
        }


@pytest.mark.parametrize("name", ["fig1", "fig2", "fig3", "fig4"])
def test_figures_render_without_overlapping_text(figures, name, tmp_path):
    figure = figures[name]
    path = tmp_path / "figures" / f"{name}.png"
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert plotting.layout_problems(figure) == []
        plotting.save_figure(figure, path)
    content = path.read_bytes()
    assert content.startswith(b"\x89PNG")
    assert len(content) > 50_000


def test_layout_check_reports_overlaps_and_clipped_text():
    figure = plt.figure(figsize=(4, 3))
    figure.text(0.5, 0.5, "first")
    figure.text(0.5, 0.5, "second")
    figure.text(0.99, 0.9, "too far right")
    problems = plotting.layout_problems(figure)
    plt.close(figure)
    assert len(problems) == 2
    assert any(p.startswith("overlap") for p in problems)
    assert any(p.startswith("off the figure") for p in problems)
