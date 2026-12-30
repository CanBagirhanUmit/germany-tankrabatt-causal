from datetime import datetime

import openpyxl
import pandas as pd
import pytest

from conftest import price_sheet
from tankrabatt.config import EUROZONE_2022
from tankrabatt.panel import (
    PANEL_COLUMNS,
    ParseError,
    _parse_date,
    assign_period,
    assign_week_rel,
    build_panel,
    load_panel,
    read_prices,
    read_vat_rates,
    save_panel,
)


def cell(frame, day, country, fuel, column):
    row = frame[
        (frame["date"] == day) & (frame["country_code"] == country) & (frame["fuel"] == fuel)
    ]
    assert len(row) == 1
    return row[column].iloc[0]


def edit(path, sheet, row, column, value):
    workbook = openpyxl.load_workbook(path)
    workbook[sheet].cell(row, column, value)
    workbook.save(path)


def test_prices_are_converted_and_restricted_to_the_sample(workbook_path):
    prices = read_prices(workbook_path, "with_tax")
    assert cell(prices, "2022-06-13", "DE", "petrol_95", "price") == pytest.approx(2.000)
    assert cell(prices, "2022-06-06", "DE", "diesel", "price") == pytest.approx(1.901)
    assert prices["date"].min() == pd.Timestamp("2022-05-30")


def test_aggregates_uk_and_other_products_are_excluded(workbook_path):
    prices = read_prices(workbook_path, "with_tax")
    assert set(prices["country_code"]) == {"DE", "PL"}
    assert set(prices["fuel"]) == {"petrol_95", "diesel"}


def test_columns_align_by_code_when_sheet_order_differs(workbook_path):
    panel = build_panel(workbook_path, workbook_path)
    assert list(panel.columns) == PANEL_COLUMNS
    for country, expected in (("DE", 1.000), ("PL", 0.800)):
        value = cell(panel, "2022-06-13", country, "petrol_95", "price_ex_tax_eur_l")
        assert value == pytest.approx(expected)
    tax = panel["price_with_tax_eur_l"] - panel["price_ex_tax_eur_l"]
    pd.testing.assert_series_equal(panel["implied_tax_eur_l"], tax, check_names=False)


def test_vat_rate_in_force_ignores_blank_updates(workbook_path):
    assert set(read_vat_rates(workbook_path)["country_code"]) == {"DE", "PL"}
    panel = build_panel(workbook_path, workbook_path)
    assert cell(panel, "2022-06-06", "PL", "diesel", "vat_rate") == pytest.approx(0.08)
    assert cell(panel, "2022-06-13", "PL", "diesel", "vat_rate") == pytest.approx(0.23)
    assert cell(panel, "2022-06-06", "DE", "diesel", "vat_rate") == pytest.approx(0.19)


def test_unexpected_unit_is_rejected(tmp_path):
    workbook = openpyxl.Workbook()
    price_sheet(workbook, "Prices", "with", ["DE"], lambda *_: 2.0, unit="1 l")
    workbook.save(tmp_path / "litres.xlsx")
    with pytest.raises(ParseError, match="not 1000 l"):
        read_prices(tmp_path / "litres.xlsx", "with_tax")


def test_non_numeric_price_is_rejected(workbook_path):
    # Column 11 is DE euro95, after the 2 leading columns and the EU and EUR blocks.
    edit(workbook_path, "Prices with taxes", 4, 11, "n.a.")
    with pytest.raises(ParseError, match=r"non-numeric price 'n\.a\.' for DE petrol_95"):
        read_prices(workbook_path, "with_tax")


def test_missing_price_sheet_is_rejected(tmp_path):
    openpyxl.Workbook().save(tmp_path / "empty.xlsx")
    with pytest.raises(ParseError, match="no sheet with"):
        read_prices(tmp_path / "empty.xlsx", "without_tax")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (datetime(2022, 6, 6, 12), "2022-06-06"),
        ("2022-06-06", "2022-06-06"),
        ("06/06/2022", "2022-06-06"),
        ("13.6.2022", "2022-06-13"),
        ("Notes:", None),
        (None, None),
        (44718, None),
    ],
)
def test_parse_date(value, expected):
    assert _parse_date(value) == (None if expected is None else pd.Timestamp(expected))


def test_period_boundaries_are_inclusive():
    days = pd.Series(pd.to_datetime(["2022-05-31", "2022-06-01", "2022-08-31", "2022-09-01"]))
    assert assign_period(days).tolist() == ["pre", "treatment", "treatment", "post"]


def test_week_rel_counts_calendar_weeks_across_gaps():
    days = pd.Series(pd.to_datetime(["2022-05-16", "2022-05-30", "2022-06-06", "2022-06-20"]))
    assert assign_week_rel(days).tolist() == [-3, -1, 0, 2]


def test_croatia_is_not_eurozone_2022():
    assert "HR" not in EUROZONE_2022
    assert len(EUROZONE_2022) == 19


def test_save_and_load_round_trip(panel, tmp_path):
    save_panel(panel, tmp_path)
    pd.testing.assert_frame_equal(load_panel(tmp_path), panel)
    assert pd.read_csv(tmp_path / "eu_fuel_panel.csv")["date"].iloc[0] == "2021-11-01"
