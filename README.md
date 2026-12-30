# Did Germany's 2022 fuel tax cut reach drivers?

![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue) ![License: MIT](https://img.shields.io/badge/license-MIT-green)

## What this project is about

In the spring of 2022, after Russia's full-scale invasion of Ukraine, fuel prices in Europe
rose sharply. Germany responded with the *Tankrabatt*: for three months, from 1 June to
31 August 2022, the government lowered the tax on fuel. If the whole saving had been passed on,
a litre of petrol would have become about 35 cents cheaper and a litre of diesel about 17 cents
cheaper. The government, however, does not set the price at the pump. Oil companies and filling
stations do, and they could have kept part of the money. So the question is simple: **how much
of the tax cut did drivers actually receive, and what happened when it ended?**

The obvious approach is to compare German prices before and after 1 June. That comparison is
misleading, because the tax was not the only thing that changed. Crude oil prices, refinery
problems and the exchange rate moved in the same weeks. If oil became more expensive in June,
German prices might barely have fallen even though the full tax cut was passed on. If oil became
cheaper, the tax cut would get credit it did not deserve.

What we really want to know is what German prices would have been *without* the tax cut. Nobody
can observe that, but we can estimate it. Other European countries faced the same oil market
without the German policy. By combining those whose prices used to move like Germany's, we can
build a realistic stand-in for "Germany without the tax cut". The gap between the real Germany
and this stand-in is our estimate of the true effect.

This only works if the comparison countries were not changing their own fuel taxes at the same
time, and in 2022 many were. Finding out which ones is therefore the first job of this
repository.

## Status

| Stage | Content | State |
|---|---|---|
| 1 | Official data, validated panel, diagnostics, tests | Done |
| 2 | Choice of comparison countries, main estimates | Done |
| 3 | Placebo tests, robustness checks, figures | Done |
| 4 | Final results | **Pending** |

## Results

**Pending.** The models, placebo tests and robustness checks have been run. Their tables are in
`outputs/tables/` and the figures in `outputs/figures/`. The final results are not written up here
yet.

## Data

All prices come from the European Commission's
[Weekly Oil Bulletin](https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en),
which reports the usual pump price in every EU country each Monday, with and without taxes. The
source permits reuse with acknowledgement.

The panel covers all 27 EU countries, petrol (Euro-super 95) and diesel, for 126 weekly dates
from 11 January 2021 to 26 June 2023: 70 before, 13 during and 43 after the tax cut. No
country-week is missing.

| Column | Meaning |
|---|---|
| `date` | Reporting date (a Monday) |
| `country_code`, `country_name` | ISO-2 code and name (Greece is `GR`) |
| `is_eurozone_2022` | Used the euro throughout 2021-2023 (see Croatia below) |
| `fuel` | `petrol_95` or `diesel` |
| `price_with_tax_eur_l`, `price_ex_tax_eur_l` | EUR per litre |
| `implied_tax_eur_l` | Difference between the two prices |
| `vat_rate` | VAT rate in force, from the bulletin's own VAT sheet |
| `is_germany` | Germany indicator |
| `period` | `pre`, `treatment` (1 June to 31 August 2022) or `post` |
| `week_rel` | Calendar weeks since 6 June 2022, the first bulletin under the tax cut |

### Things to know about the source

- **One workbook, not two.** The full history is a single file with one sheet per price type. The
  separate "with taxes" and "without taxes" downloads on the page contain only the latest week.
- **Units.** The workbook states prices in EUR per 1,000 litres, also for countries outside the
  euro area. The parser checks the unit of every column it reads.
- **Skipped weeks.** There is no bulletin around Easter and at the end of the year. `week_rel`
  counts calendar weeks, so it has gaps there instead of being shifted.
- **Croatia** adopted the euro on 1 January 2023, in the middle of the sample. It is marked as
  *not* a euro country because its 2021-2022 prices were set in kuna.
- **Malta** reports the same price in every week of the sample.
- **The price without tax is calculated, not observed.** It moves with the tax rates on file, so
  a match between implied and statutory tax confirms the data, not that drivers benefited.

### Checks on the comparison countries

`scripts/inspect_panel.py` measures how much each country's implied tax moved in 2022 and marks
changes of at least EUR 0.03 per litre. It reports two versions:

- **raw**: the observed change. VAT is a percentage, so this also moves when only the oil price
  moves, and it marks countries that changed no tax at all.
- **policy**: the change after removing VAT on the movement of the pre-tax price. What remains
  comes from changed tax rates. For Germany it reproduces the legal cut (EUR 0.3516 for petrol,
  EUR 0.1671 for diesel) to four decimals.

Neither version can see measures that are not taxes. This matters most for **France**, whose
state-funded pump rebate is included in the reported pre-tax price: relative to unaffected
countries, French petrol drops by about EUR 0.14 in the first week of April 2022 and by about
EUR 0.11 more in the first week of September 2022, just as the German tax cut ends. **Spain** also
ran a rebate, but its reported prices show no such step. Price caps, as in **Hungary**, are
invisible to the check as well.

### The comparison groups

| Pool | Countries | Purpose |
|---|---|---|
| `clean_10` | AT, BG, DK, EE, FI, GR, LT, LV, RO, SK | Main pool: no fuel tax change in 2022 |
| `clean_strict_6` | DK, EE, FI, LT, LV, SK | Second main pool: also no known supply shock or rebate |
| `clean_eurozone_7` | AT, EE, FI, GR, LT, LV, SK | Euro-area members of `clean_10` |
| `eu_naive_25` | All except Germany and Malta | Shows the bias from countries that cut taxes too |

`clean_strict_6` leaves out four members of `clean_10`. **Austria** lost most of the capacity of its
only refinery, Schwechat, from 3 June to early October 2022, which made Austrian fuel dearer in
exactly the months of the German tax cut. **Bulgaria**, **Romania** and **Greece** (diesel) paid
rebates outside the tax system, which the check above cannot see.

One known issue remains in both main pools. **Finland** lowered its biofuel blending requirement for
2022, and **Latvia** [suspended its own](https://eng.lsm.lv/article/economy/economy/latvia-suspends-mandatory-biofuel-blend-to-slow-price-hikes.a461449/)
from July 2022, both to slow the rise in fuel prices. To the extent that this worked, prices in the
comparison group are too low and the effect of the German tax cut is understated.

## Reproduce

Python 3.11 or newer is required. In Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"

python scripts/fetch_data.py      # download the workbook, write data/raw/manifest.json
python scripts/build_panel.py     # parse, validate, write data/processed/
python scripts/inspect_panel.py   # print diagnostics, write outputs/tables/
python scripts/run_models.py      # estimate all models, write outputs/tables/
python scripts/run_robustness.py  # placebo and robustness checks, write outputs/tables/
python scripts/make_figures.py    # draw the figures, write outputs/figures/

ruff check .
pytest -v
```

On Linux or macOS, activate the environment with `source .venv/bin/activate`.

The Commission updates the workbook every week and may revise past values. The manifest records
the URL, download time, size and SHA-256 checksum of the file used, and the panel is only built
from a file that matches it. If the download page changes, `fetch_data.py` accepts
`--with-tax-url`, `--without-tax-url`, `--with-tax-file` and `--without-tax-file`; give the same
value for both when one workbook holds both price types.

## Layout

```text
scripts/            fetch_data.py, build_panel.py, inspect_panel.py, run_models.py,
                    run_robustness.py, make_figures.py
src/tankrabatt/
  config.py         dates, countries, statutory amounts, thresholds
  io.py             link discovery, download, checksums
  panel.py          workbook parser and panel construction
  validation.py     integrity rules the panel must pass
  diagnostics.py    coverage, statutory check, comparison-country scan
  models/           difference-in-differences, synthetic control, on-off dynamics,
                    placebo inference and robustness checks
  plotting.py       figures
tests/              offline tests on synthetic workbooks and price panels
data/raw/           manifest.json (the workbook itself is not tracked)
data/processed/     eu_fuel_panel.parquet and .csv
outputs/tables/     diagnostic, model and robustness tables
outputs/figures/    figures (PNG, 300 dpi)
```

## License

Code: [MIT](LICENSE). Price data: © European Commission, reused with acknowledgement.
