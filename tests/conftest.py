"""Synthetic workbooks and panels that mirror the layout of the official files."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from tankrabatt.config import EU27, FUELS
from tankrabatt.panel import assemble_panel

LABELS = {"euro95": "Euro-super 95  (I)", "diesel": "Gas oil automobile", "fuel_oil_1": "Fuel oil"}
DATES = [datetime(2022, 6, 13), datetime(2022, 6, 6), datetime(2022, 5, 30), datetime(2005, 1, 3)]


def price_sheet(workbook, title: str, concept: str, codes: list[str], prices, unit="1000 l"):
    """Write one price sheet; ``prices(code, product, row_index)`` supplies the cells."""
    sheet = workbook.create_sheet(title)
    header, labels, units = ["Consumer prices", "CTR"], [None, None], ["Date", None]
    layout = []
    for code in codes:
        for product, label in LABELS.items():
            header.append(f"{code}_price_{concept}_tax_{product}")
            labels.append(label)
            units.append("t" if product == "fuel_oil_1" else unit)
            layout.append((code, product))
        header.append("CTR")
        labels.append(None)
        units.append(None)
        layout.append(None)
    for row in (header, labels, units):
        sheet.append(row)
    for i, day in enumerate(DATES):
        # Every block of products is followed by a country marker column.
        row = ["XX_" if x is None else prices(*x, i) for x in layout]
        sheet.append([day, None, *row])
    sheet.append([])
    sheet.append(["Notes:", "Prices are weighted averages."])
    return sheet


def vat_sheet(workbook):
    sheet = workbook.create_sheet("VAT")
    sheet.append([None, None, "VAT (Value added tax), %"])
    sheet.append(["CTR"])
    sheet.append([None, "Since:", "Euro-super 95  (I)", "Gas oil automobile Automotive gas oil"])
    sheet.append([None, None, "1000 l", "1000 l"])
    sheet.append(["DE_", datetime(2021, 1, 1), 19, 19])
    sheet.append([None, datetime(2020, 7, 1), 16, 16])
    sheet.append(["PL_", datetime(2022, 6, 10), 23, 23])
    sheet.append([None, datetime(2022, 6, 1), None, None])
    sheet.append([None, datetime(2022, 2, 1), 8, 8])
    sheet.append(["UK_", datetime(2011, 1, 4), 20, 20])


@pytest.fixture
def workbook_path(tmp_path: Path) -> Path:
    """A history workbook whose two price sheets list the countries in different order."""
    base = {("DE", "euro95"): 2000, ("DE", "diesel"): 1900, ("PL", "euro95"): 1600}
    base |= {("PL", "diesel"): 1500}

    def with_tax(code, product, i):
        return base.get((code, product), 9999) + i

    def without_tax(code, product, i):
        return base.get((code, product), 9999) / 2 + i

    workbook = openpyxl.Workbook()
    workbook.remove(workbook.active)
    price_sheet(workbook, "Prices with taxes", "with", ["EU", "EUR", "DE", "PL", "UK"], with_tax)
    price_sheet(workbook, "Prices wo taxes", "wo", ["PL", "EUR", "DE", "UK"], without_tax)
    vat_sheet(workbook)
    path = tmp_path / "history.xlsx"
    workbook.save(path)
    return path


@pytest.fixture
def panel() -> pd.DataFrame:
    """A valid EU-27 panel in which only DE and LU change taxes.

    Ex-tax prices rise by 0.20 EUR/L from May 2022, so implied tax drifts up through VAT
    even in countries without any policy change. Malta's price is frozen.
    """
    dates = pd.date_range("2021-11-01", "2022-10-31", freq="7D")
    cuts = {("DE", "petrol_95"): 0.2955, ("DE", "diesel"): 0.1404}
    records = []
    for country in EU27:
        for fuel in FUELS:
            for day in dates:
                ex_tax = 0.80 if country == "MT" or day < pd.Timestamp("2022-05-01") else 1.00
                excise = 0.60
                if pd.Timestamp("2022-06-01") <= day <= pd.Timestamp("2022-08-31"):
                    excise -= cuts.get((country, fuel), 0.0)
                if country == "LU" and day >= pd.Timestamp("2022-04-01"):
                    excise -= 0.10
                records.append((day, country, fuel, ex_tax, (ex_tax + excise) * 1.19))
    frame = pd.DataFrame(records, columns=["date", "country_code", "fuel", "ex", "with"])
    keys = ["date", "country_code", "fuel"]
    vat = frame[["country_code", "fuel"]].drop_duplicates()
    vat = vat.assign(since=pd.Timestamp("2020-01-01"), vat_rate=0.19)
    return assemble_panel(
        frame[[*keys, "with"]].rename(columns={"with": "price"}),
        frame[[*keys, "ex"]].rename(columns={"ex": "price"}),
        vat,
    )
