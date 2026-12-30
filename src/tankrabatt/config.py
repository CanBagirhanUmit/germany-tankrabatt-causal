"""Study constants: paths, dates, country definitions and statutory tax cuts."""

from __future__ import annotations

from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
TABLES_DIR = ROOT / "outputs" / "tables"
FIGURES_DIR = ROOT / "outputs" / "figures"
MANIFEST_PATH = RAW_DIR / "manifest.json"
PANEL_STEM = "eu_fuel_panel"

SAMPLE_START = date(2021, 1, 1)
SAMPLE_END = date(2023, 6, 30)
TREATMENT_START = date(2022, 6, 1)
TREATMENT_END = date(2022, 8, 31)

FUELS = ("petrol_95", "diesel")

EU27 = {
    "AT": "Austria",
    "BE": "Belgium",
    "BG": "Bulgaria",
    "CY": "Cyprus",
    "CZ": "Czechia",
    "DE": "Germany",
    "DK": "Denmark",
    "EE": "Estonia",
    "ES": "Spain",
    "FI": "Finland",
    "FR": "France",
    "GR": "Greece",
    "HR": "Croatia",
    "HU": "Hungary",
    "IE": "Ireland",
    "IT": "Italy",
    "LT": "Lithuania",
    "LU": "Luxembourg",
    "LV": "Latvia",
    "MT": "Malta",
    "NL": "Netherlands",
    "PL": "Poland",
    "PT": "Portugal",
    "RO": "Romania",
    "SE": "Sweden",
    "SI": "Slovenia",
    "SK": "Slovakia",
}

# Members that used the euro throughout 2021-2023. Croatia adopted it on 1 January 2023,
# inside the sample window, so it is deliberately excluded: its 2021-2022 prices were set
# in kuna and carry (small) exchange-rate noise after conversion to EUR.
EUROZONE_2022 = frozenset(EU27) - {"BG", "CZ", "DK", "HR", "HU", "PL", "RO", "SE"}

# Statutory Tankrabatt in EUR per litre, including the 19% VAT levied on the energy tax.
STATUTORY_CUT_EUR_L = {"petrol_95": 0.3516, "diesel": 0.1671}

LITRES_PER_REPORTING_UNIT = 1000.0
PRICE_BOUNDS_EUR_L = (0.30, 4.00)
CONTAMINATION_THRESHOLD_EUR_L = 0.03

# Calendar windows (inclusive) used by the implied-tax diagnostics.
WINDOWS = {
    "2021-11": (date(2021, 11, 1), date(2021, 11, 30)),
    "2022-02": (date(2022, 2, 1), date(2022, 2, 28)),
    "2022-05": (date(2022, 5, 1), date(2022, 5, 31)),
    "2022-06..08": (TREATMENT_START, TREATMENT_END),
    "2022-09": (date(2022, 9, 1), date(2022, 9, 30)),
}

# Shift name -> (baseline window, comparison window).
SCAN_SHIFTS = {
    "spring": ("2022-02", "2022-05"),
    "summer": ("2022-05", "2022-06..08"),
    "autumn": ("2022-06..08", "2022-09"),
}
# Cuts in force from 1 February 2022 or earlier are already inside the "spring" baseline,
# so they need an earlier one.
EARLY_SHIFTS = {"winter": ("2021-11", "2022-02")}

# --- Causal models -----------------------------------------------------------------------

TREATED = "DE"
OUTCOMES = ("price_with_tax_eur_l", "price_ex_tax_eur_l")
VAT_RATE_DE = 0.19

# Comparison countries. The implied-tax scan finds no fuel tax change between February and
# September 2022 in any member of the clean pools. Austria introduced a CO2 price on 1 October
# 2022, which raises every counterfactual that contains it from then on. ``clean_10`` is the
# pre-specified *tax-clean* pool, but the scan only sees taxes, and four members have other
# problems in 2022:
#   AT      supply shock: the Schwechat refinery, the only one in the country, lost most of its
#           capacity from 3 June to early October 2022
#   BG, RO  rebates at the pump from July to December, paid outside the tax system
#   GR      diesel subsidy from April, paid outside the tax system
# ``clean_strict_6`` is the co-primary pool without these four. It still contains FI, which
# lowered its biofuel blending requirement from 8 July 2022, and LV, which suspended its own from
# 1 July 2022. Any price relief from that makes the counterfactual too low and understates the
# effect.
DONOR_POOLS = {
    "clean_10": ("AT", "BG", "DK", "EE", "FI", "GR", "LT", "LV", "RO", "SK"),
    "clean_strict_6": ("DK", "EE", "FI", "LT", "LV", "SK"),
    "clean_eurozone_7": ("AT", "EE", "FI", "GR", "LT", "LV", "SK"),
    # Contamination benchmark: includes countries that cut fuel taxes themselves. Malta is
    # left out because its regulated price never changes.
    "eu_naive_25": tuple(c for c in EU27 if c not in {"DE", "MT"}),
}
PRIMARY_POOLS = ("clean_10", "clean_strict_6")

# Estimation windows (inclusive).
PRE_PERIOD = (date(2021, 1, 11), date(2022, 5, 30))
SPRING_2022 = (date(2022, 3, 1), date(2022, 5, 30))
TREATMENT_PERIOD = (TREATMENT_START, TREATMENT_END)
POST_PERIOD = (date(2022, 9, 1), date(2022, 12, 31))
DID_WINDOWS = {
    "static_2022": (date(2022, 1, 1), date(2022, 12, 31)),
    "static_full": (date(2021, 1, 11), SAMPLE_END),
}

EVENT_WEEKS = (-20, 16)
EVENT_REFERENCE_WEEK = -1
PRETREND_LEADS = {"12w": (-12, -2), "20w": (-20, -2)}

# Phases of the weekly gap, in chronological order.
PHASES = {
    "may": (date(2022, 5, 1), date(2022, 5, 31)),
    "jun_w1": (date(2022, 6, 6), date(2022, 6, 6)),
    "jun_w1_2": (date(2022, 6, 6), date(2022, 6, 13)),
    "jun": (date(2022, 6, 1), date(2022, 6, 30)),
    "jul": (date(2022, 7, 1), date(2022, 7, 31)),
    "aug": (date(2022, 8, 1), date(2022, 8, 31)),
    "jun_aug": TREATMENT_PERIOD,
    "sep_w1": (date(2022, 9, 5), date(2022, 9, 5)),
    "sep": (date(2022, 9, 1), date(2022, 9, 30)),
    "oct_dec": (date(2022, 10, 1), date(2022, 12, 31)),
}

# --- Placebo inference and robustness ----------------------------------------------------

# Placebo units that fit this many times worse than Germany before the cut are dropped in the
# filtered permutation test.
PLACEBO_RMSPE_FILTER = 2.0

# A tax cut that never happened, one year before the real one (inclusive windows).
FAKE_PRE_PERIOD = (date(2021, 1, 11), date(2021, 5, 31))
FAKE_TREATMENT_PERIOD = (date(2021, 6, 1), date(2021, 8, 31))

# The Rhine was too low for fully loaded fuel barges in August 2022, which raised prices in
# southern and western Germany for reasons unrelated to the tax.
RHINE_SPLIT = {
    "jun_jul": (date(2022, 6, 1), date(2022, 7, 31)),
    "aug": (date(2022, 8, 1), date(2022, 8, 31)),
}
MARCH_2022 = (date(2022, 3, 1), date(2022, 3, 31))

# Estonia's reported prices drop by 21 to 28 cents for one week on 2022-07-25 and 2022-11-21,
# with no counterpart in neighbouring countries.
STRICT_POOL_NO_EE = tuple(c for c in DONOR_POOLS["clean_strict_6"] if c != "EE")
