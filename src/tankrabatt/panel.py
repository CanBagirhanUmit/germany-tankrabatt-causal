"""Parse the Weekly Oil Bulletin history into a tidy country-fuel-week panel."""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path

import openpyxl
import pandas as pd

from tankrabatt.config import (
    EU27,
    EUROZONE_2022,
    LITRES_PER_REPORTING_UNIT,
    PANEL_STEM,
    SAMPLE_END,
    SAMPLE_START,
    TREATMENT_END,
    TREATMENT_START,
)

PANEL_COLUMNS = [
    "date",
    "country_code",
    "country_name",
    "is_eurozone_2022",
    "fuel",
    "price_with_tax_eur_l",
    "price_ex_tax_eur_l",
    "implied_tax_eur_l",
    "vat_rate",
    "is_germany",
    "period",
    "week_rel",
]
KEYS = ["date", "country_code", "fuel"]

_PRICE_CODE = re.compile(r"^([A-Z]{2,3})_price_(with|wo)_tax_(euro95|diesel)$")
_FUEL_NAMES = {"euro95": "petrol_95", "diesel": "diesel"}
_CONCEPTS = {"with_tax": "with", "without_tax": "wo"}
_HEADER_SEARCH_ROWS = 15
_VAT_SHEET = "VAT"


class ParseError(ValueError):
    """A workbook does not have the layout this parser was written for."""


def _parse_date(value: object) -> pd.Timestamp | None:
    """Excel dates and day-first/ISO text dates; anything else (notes, blanks) is None."""
    if isinstance(value, datetime | date):
        return pd.Timestamp(value).normalize()
    if isinstance(value, str):
        text = value.strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return pd.to_datetime(text, format="%Y-%m-%d")
        if re.fullmatch(r"\d{1,2}[./-]\d{1,2}[./-]\d{4}", text):
            return pd.to_datetime(re.sub(r"[./-]", "/", text), format="%d/%m/%Y")
    return None


def _price_columns(row: Iterable, concept: str) -> dict[int, tuple[str, str]]:
    """Column index -> (country code, fuel), for EU-27 members only.

    The sheets also carry EU and euro-area averages and the United Kingdom.
    """
    columns = {}
    for idx, value in enumerate(row):
        match = _PRICE_CODE.match(value.strip()) if isinstance(value, str) else None
        if match and match[2] == concept and match[1] in EU27:
            columns[idx] = (match[1], _FUEL_NAMES[match[3]])
    return columns


def _parse_price_rows(rows: list[tuple], concept: str, sheet: str) -> pd.DataFrame:
    head = rows[:_HEADER_SEARCH_ROWS]
    columns = next((c for row in head if (c := _price_columns(row, concept))), {})
    unit_row = next(
        (i for i, r in enumerate(head) if isinstance(r[0], str) and r[0].strip() == "Date"), None
    )
    if unit_row is None:
        raise ParseError(f"Sheet {sheet!r}: no row starting with 'Date' found")
    if len(set(columns.values())) != len(columns):
        raise ParseError(f"Sheet {sheet!r}: duplicate country/fuel columns")

    for idx, (country, fuel) in columns.items():
        unit = str(rows[unit_row][idx]).strip().lower().replace(" ", "")
        if unit != "1000l":
            raise ParseError(f"Sheet {sheet!r}: {country} {fuel} unit is {unit!r}, not 1000 l")

    records = []
    for row in rows[unit_row + 1 :]:
        day = _parse_date(row[0]) if row else None
        if day is None or not SAMPLE_START <= day.date() <= SAMPLE_END:
            continue
        for idx, (country, fuel) in columns.items():
            value = row[idx] if idx < len(row) else None
            if value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise ParseError(
                    f"Sheet {sheet!r}: non-numeric price {value!r} for {country} {fuel} "
                    f"on {day.date()}"
                )
            records.append((day, country, fuel, value / LITRES_PER_REPORTING_UNIT))
    if not records:
        raise ParseError(f"Sheet {sheet!r}: no prices between {SAMPLE_START} and {SAMPLE_END}")
    return pd.DataFrame(records, columns=[*KEYS, "price"])


def read_prices(path: Path, role: str) -> pd.DataFrame:
    """Prices in EUR per litre for ``role`` ("with_tax" or "without_tax").

    The sheet is found through its machine-readable column codes, not its title.
    """
    concept = _CONCEPTS[role]
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in workbook:
            head = sheet.iter_rows(max_row=_HEADER_SEARCH_ROWS, values_only=True)
            if any(_price_columns(row, concept) for row in head):
                rows = list(sheet.iter_rows(values_only=True))
                return _parse_price_rows(rows, concept, sheet.title)
    finally:
        workbook.close()
    raise ParseError(f"{path.name}: no sheet with '*_price_{concept}_tax_*' columns")


def read_vat_rates(path: Path) -> pd.DataFrame:
    """VAT rates (as fractions) with the date each took effect.

    Blank rates mean "no change recorded" in the source and are dropped, so the previous
    rate stays in force.
    """
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        if _VAT_SHEET not in workbook.sheetnames:
            raise ParseError(f"{path.name}: sheet {_VAT_SHEET!r} not found")
        rows = list(workbook[_VAT_SHEET].iter_rows(values_only=True))
    finally:
        workbook.close()

    header = next((r for r in rows if len(r) > 3 and r[1] == "Since:"), None)
    if header is None or "95" not in str(header[2]) or "automobile" not in str(header[3]):
        raise ParseError(f"Sheet {_VAT_SHEET!r}: expected Since / Euro-super 95 / diesel columns")

    records, country = [], None
    for row in rows[rows.index(header) + 1 :]:
        if isinstance(row[0], str) and re.fullmatch(r"[A-Z]{2}_", row[0].strip()):
            country = row[0].strip()[:2]
        since = _parse_date(row[1])
        if country not in EU27 or since is None:
            continue
        for fuel, rate in zip(("petrol_95", "diesel"), row[2:4], strict=True):
            if rate is not None:
                records.append((country, fuel, since, rate / 100))
    return pd.DataFrame(records, columns=["country_code", "fuel", "since", "vat_rate"])


def assign_period(dates: pd.Series) -> pd.Series:
    period = pd.Series("treatment", index=dates.index)
    period[dates < pd.Timestamp(TREATMENT_START)] = "pre"
    period[dates > pd.Timestamp(TREATMENT_END)] = "post"
    return period


def assign_week_rel(dates: pd.Series) -> pd.Series:
    """Calendar weeks since the first observation on or after 1 June 2022.

    Weeks without a bulletin (Easter, Christmas) leave a gap in the index rather than
    shifting it, so equal differences always mean equal elapsed time.
    """
    first_treated = dates[dates >= pd.Timestamp(TREATMENT_START)].min()
    return (dates - first_treated).dt.days // 7


def assemble_panel(
    with_tax: pd.DataFrame, without_tax: pd.DataFrame, vat: pd.DataFrame
) -> pd.DataFrame:
    """Join the two price concepts and derive the study variables."""
    # An outer join keeps one-sided observations visible to validation as missing prices.
    panel = with_tax.rename(columns={"price": "price_with_tax_eur_l"}).merge(
        without_tax.rename(columns={"price": "price_ex_tax_eur_l"}), on=KEYS, how="outer"
    )
    panel["date"] = panel["date"].astype("datetime64[ns]")
    vat = vat.assign(since=vat["since"].astype("datetime64[ns]")).sort_values("since")
    panel = pd.merge_asof(
        panel.sort_values("date"),
        vat,
        left_on="date",
        right_on="since",
        by=["country_code", "fuel"],
    )
    panel["country_name"] = panel["country_code"].map(EU27)
    panel["is_eurozone_2022"] = panel["country_code"].isin(EUROZONE_2022)
    panel["implied_tax_eur_l"] = panel["price_with_tax_eur_l"] - panel["price_ex_tax_eur_l"]
    panel["is_germany"] = panel["country_code"] == "DE"
    panel["period"] = assign_period(panel["date"])
    panel["week_rel"] = assign_week_rel(panel["date"])
    return panel[PANEL_COLUMNS].sort_values(["country_code", "fuel", "date"], ignore_index=True)


def build_panel(with_tax_path: Path, without_tax_path: Path) -> pd.DataFrame:
    return assemble_panel(
        read_prices(with_tax_path, "with_tax"),
        read_prices(without_tax_path, "without_tax"),
        read_vat_rates(with_tax_path),
    )


def save_panel(panel: pd.DataFrame, directory: Path) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    parquet, csv = (directory / f"{PANEL_STEM}.{ext}" for ext in ("parquet", "csv"))
    panel.to_parquet(parquet, index=False)
    panel.to_csv(csv, index=False, date_format="%Y-%m-%d", float_format="%.6f", lineterminator="\n")
    return [parquet, csv]


def load_panel(directory: Path) -> pd.DataFrame:
    path = directory / f"{PANEL_STEM}.parquet"
    if not path.is_file():
        raise FileNotFoundError(f"{path} not found. Run scripts/build_panel.py first.")
    return pd.read_parquet(path)
