import pandas as pd
import pytest

from tankrabatt.config import EARLY_SHIFTS
from tankrabatt.diagnostics import (
    contamination_scan,
    coverage_summary,
    is_shift,
    missingness,
    statutory_check,
)


def row(scan, country, fuel="petrol_95"):
    return scan.set_index(["country_code", "fuel"]).loc[(country, fuel)]


def test_statutory_cut_is_recovered_net_of_price_driven_vat(panel):
    check = statutory_check(panel).set_index("fuel")
    assert check.loc["petrol_95", "cut_policy"] == pytest.approx(-0.2955 * 1.19)
    assert check.loc["diesel", "expiry_policy"] == pytest.approx(0.1404 * 1.19)


def test_real_tax_cut_is_flagged_on_both_measures(panel):
    luxembourg = row(contamination_scan(panel), "LU")
    assert luxembourg["spring_policy"] == pytest.approx(-0.119)
    assert luxembourg["flag_raw"]
    assert luxembourg["flag_policy"]


def test_price_driven_vat_is_flagged_raw_but_not_as_policy(panel):
    austria = row(contamination_scan(panel), "AT")
    assert austria["spring_raw"] == pytest.approx(0.19 * 0.20)
    assert austria["spring_policy"] == pytest.approx(0.0)
    assert austria["flag_raw"]
    assert not austria["flag_policy"]


def test_stable_country_is_clean(panel):
    malta = row(contamination_scan(panel), "MT")
    assert not malta["flag_raw"]
    assert not malta["flag_policy"]


def test_vat_rate_change_counts_as_policy(panel):
    # VAT falls from 19% to 8% in February 2022 with ex-tax price and excise unchanged.
    poland = (panel["country_code"] == "PL") & (panel["date"] >= "2022-02-01")
    ex_tax, tax = panel["price_ex_tax_eur_l"], panel["implied_tax_eur_l"]
    excise = (ex_tax + tax) / 1.19 - ex_tax
    panel.loc[poland, "vat_rate"] = 0.08
    panel.loc[poland, "implied_tax_eur_l"] = 0.08 * (ex_tax + excise) + excise
    assert not row(contamination_scan(panel), "PL")["flag_policy"]
    early = row(contamination_scan(panel, EARLY_SHIFTS), "PL")
    assert early["winter_policy"] == pytest.approx(-0.11 * (0.80 + 0.60))
    assert early["flag_policy"]


def test_threshold_is_inclusive():
    shifts = pd.Series([0.03, -0.03, 0.33 - 0.30, 0.0299])
    assert is_shift(shifts).tolist() == [True, True, True, False]


def test_scan_covers_every_series_and_is_sorted(panel):
    scan = contamination_scan(panel)
    assert len(scan) == 27 * 2
    assert scan["fuel"].tolist() == ["petrol_95"] * 27 + ["diesel"] * 27
    assert scan["country_code"].iloc[0] == "DE"
    for _, group in scan.groupby("fuel"):
        assert group["max_abs_raw"].is_monotonic_decreasing


def test_coverage_and_missingness(panel):
    summary = coverage_summary(panel)
    assert summary["weeks_treatment"] == 13
    assert str(summary["last_date_before_2022-06-01"]) == "2022-05-30"
    assert str(summary["first_date_from_2022-09-01"]) == "2022-09-05"
    assert missingness(panel).to_numpy().sum() == 0
    no_france = panel[panel["country_code"] != "FR"]
    assert missingness(no_france).loc["FR", "diesel"] == panel["date"].nunique()
