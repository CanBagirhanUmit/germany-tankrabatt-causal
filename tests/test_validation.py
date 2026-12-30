import numpy as np
import pandas as pd
import pytest

from tankrabatt.validation import PanelValidationError, validate_panel

WITH, EX = "price_with_tax_eur_l", "price_ex_tax_eur_l"


def test_valid_panel_has_no_gaps(panel):
    assert validate_panel(panel).empty


def test_duplicate_keys(panel):
    with pytest.raises(PanelValidationError, match="duplicate"):
        validate_panel(pd.concat([panel, panel.iloc[[0]]], ignore_index=True))


def test_missing_country(panel):
    with pytest.raises(PanelValidationError, match="without diesel data: FR"):
        validate_panel(panel[panel["country_code"] != "FR"])


def test_negative_implied_tax(panel):
    panel.loc[5, EX] = panel.loc[5, WITH] + 0.01
    with pytest.raises(PanelValidationError, match="price with tax not above"):
        validate_panel(panel)


def test_non_positive_price(panel):
    panel.loc[5, EX] = 0.0
    with pytest.raises(PanelValidationError, match="non-positive price_ex_tax"):
        validate_panel(panel)


@pytest.mark.parametrize("factor", [1000, 1 / 1000])
def test_unit_errors(panel, factor):
    panel[[WITH, EX]] *= factor
    with pytest.raises(PanelValidationError, match="unit error"):
        validate_panel(panel)


def test_one_sided_missing_price(panel):
    panel.loc[5, EX] = np.nan
    with pytest.raises(PanelValidationError, match="missing price"):
        validate_panel(panel)


def test_missing_vat_rate(panel):
    panel.loc[5, "vat_rate"] = np.nan
    with pytest.raises(PanelValidationError, match="VAT rate"):
        validate_panel(panel)


def test_all_problems_are_reported_together(panel):
    panel.loc[5, EX] = 0.0
    panel = panel[panel["country_code"] != "FR"]
    with pytest.raises(PanelValidationError) as error:
        validate_panel(panel)
    assert "FR" in str(error.value)
    assert "non-positive" in str(error.value)


def test_isolated_gap_is_returned_not_raised(panel):
    dropped = panel.iloc[3]
    gaps = validate_panel(panel.drop(index=3))
    assert len(gaps) == 1
    assert gaps.iloc[0]["date"] == dropped["date"]
    assert gaps.iloc[0]["country_code"] == dropped["country_code"]
