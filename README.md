# Did Germany's 2022 fuel tax cut reach drivers?

[![CI](https://github.com/CanBagirhanUmit/germany-tankrabatt-causal/actions/workflows/ci.yml/badge.svg)](https://github.com/CanBagirhanUmit/germany-tankrabatt-causal/actions/workflows/ci.yml) [![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml) [![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

## What this project is about

In the spring of 2022, after Russia's full-scale invasion of Ukraine, fuel prices in Europe rose
sharply. Germany responded with the *Tankrabatt*: for three months, from 1 June to 31 August 2022,
the government lowered the tax on fuel. If the whole saving had been passed on, a litre of petrol
would have become about 35 cents cheaper and a litre of diesel about 17 cents cheaper. The
government, however, does not set the price at the pump. Oil companies and filling stations do, and
they could have kept part of the money. So the question is simple: **how much of the tax cut did
drivers actually receive, and what happened when it ended?**

The obvious approach is to compare German prices before and after 1 June. That comparison is
misleading, because the tax was not the only thing that changed. In the first week of the tax cut,
German petrol became 19 cents cheaper, which looks like little more than half of the promised
saving. But in that same week, petrol became about 11 cents *more* expensive in a weighted average
of comparable countries. Without the tax cut, German drivers would probably have paid more too, so
the true effect was larger than it looked.

What we really want to know is what German prices would have been *without* the tax cut. Nobody can
observe that, but we can estimate it. Other European countries faced the same oil market without the
German policy. By combining those whose prices used to move like Germany's, we build a "synthetic
twin" of Germany that never cut its tax. The gap between the real Germany and its twin is our
estimate of the effect.

**The short answer:**

- **Petrol: most of the tax cut reached drivers**, roughly 85–95% of it when Germany is compared
  only with countries that did not cut fuel taxes and had no known rebate or refinery outage.
- **Diesel: much less certain.** Our best reading is roughly 65–85% over the three months, but the
  result depends on the method. Drivers seem to have received the full amount in June and July, and
  only a small part of it in August.
- **No convincing evidence of "rockets and feathers"**, the suspicion that prices shoot up when a
  tax returns but float down slowly when it is cut.
- **The choice of comparison countries matters a great deal.** Many EU governments cut their own
  fuel taxes in 2022. Using them all as a simple average makes the German tax cut look far weaker
  than it was: 62% for petrol and 21% for diesel.

These are estimates from one country and one summer, not exact measurements. The rest of this page
shows how they were made and where they could be wrong.

## Key findings at a glance

Each estimate combines a group of comparison countries (a *donor pool*) with a method.

| Donor pool | Countries | Purpose |
|---|---|---|
| `clean_strict_6` | DK, EE, FI, LT, LV, SK | Strict pool: no fuel tax change between February and September 2022, no known rebate or refinery outage |
| `clean_10` | the six above plus AT, BG, GR, RO | Pre-specified pool: no fuel tax change between February and September 2022 |
| `clean_eurozone_7` | AT, EE, FI, GR, LT, LV, SK | Euro members of `clean_10`, so no exchange-rate noise |
| `eu_naive_25` | all EU countries except Germany and Malta | Benchmark: shows the bias from countries that cut taxes too |

- **Synthetic control (SCM)** weights the donors so that their average tracks Germany from January
  2021 to May 2022. The *classic* version matches price levels. The *demeaned* version matches
  movements and allows a constant price difference.
- **Difference-in-differences (DiD)** gives every donor the same weight. *DiD 2022* uses January to
  May 2022 as the baseline, the *full-sample* version starts in January 2021.

The table shows the average effect from June to August 2022 in EUR per litre (*ATT*) and the implied
*pass-through*, the share of the legal cut (EUR 0.3516 for petrol, EUR 0.1671 for diesel) that
reached the pump. The *pre-tax check* repeats the estimate with prices before tax. Zero means full
pass-through, and a positive value means that sellers kept part of the cut. The percentage in
brackets is the pass-through this implies.

| Donor pool | Method | Petrol: ATT | Pass-through | Pre-tax check | Diesel: ATT | Pass-through | Pre-tax check |
|---|---|---:|---:|---:|---:|---:|---:|
| `clean_strict_6` | Demeaned SCM | −0.331 | **94%** | +0.027 (91%) | −0.132 | **79%** | +0.046 (67%) |
|  | Classic SCM | −0.333 | **95%** | +0.040 (86%) | −0.132 | **79%** | +0.048 (66%) |
|  | DiD 2022 | −0.341 | **97%** | +0.014 (95%) | −0.167 | **100%** | +0.005 (97%) |
|  | Full-sample DiD | −0.313 | **89%** | +0.043 (85%) | −0.112 | **67%** | +0.058 (59%) |
| `clean_10` | Demeaned SCM | −0.388 | **110%** | −0.023 (108%) | −0.145 | **87%** | +0.029 (79%) |
|  | Classic SCM | −0.355 | **101%** | +0.038 (87%) | −0.142 | **85%** | +0.046 (67%) |
|  | DiD 2022 | −0.350 | **100%** | +0.006 (98%) | −0.173 | **104%** | 0.000 (100%) |
|  | Full-sample DiD | −0.318 | **90%** | +0.039 (87%) | −0.107 | **64%** | +0.062 (56%) |
| `clean_eurozone_7` | Demeaned SCM | −0.388 | **110%** | −0.023 (108%) | −0.145 | **87%** | +0.029 (79%) |
|  | Classic SCM | −0.355 | **101%** | +0.067 (77%)† | −0.142 | **85%** | +0.046 (67%) |
|  | DiD 2022 | −0.353 | **100%** | +0.003 (99%) | −0.162 | **97%** | +0.008 (94%) |
|  | Full-sample DiD | −0.324 | **92%** | +0.032 (89%) | −0.103 | **61%** | +0.064 (54%) |
| `eu_naive_25` | Demeaned SCM | −0.353 | **100%** | −0.014 (105%) | −0.131 | **78%** | +0.006 (96%) |
|  | Classic SCM | −0.311 | **88%** | +0.050 (83%) | −0.131 | **78%** | +0.011 (92%) |
|  | DiD 2022 | −0.284 | **81%** | +0.019 (94%) | −0.128 | **77%** | −0.002 (101%) |
|  | Full-sample DiD | −0.218 | **62%** | +0.059 (80%) | −0.036 | **21%** | +0.064 (54%) |

† Not usable, see [Limitations](#limitations-and-scope).

- **Petrol.** In the strict pool, the four methods give 89–97% from pump prices and 85–95% from
  pre-tax prices. In this table, values above 100% appear only in pools that contain Austria, for a reason
  explained below.
- **Diesel.** The strict pool gives 67–100% from pump prices and 59–97% from pre-tax prices. The top
  of both ranges is DiD 2022, which is inflated by the price spike of March 2022. Without March it
  falls from 100% to 79%. This is why we read the evidence as roughly 65–85% and not as full
  pass-through.
- **`clean_eurozone_7` is not independent confirmation.** In the demeaned SCM it relies on the same
  two countries as `clean_10`, Austria and Finland, so the results are almost identical.

![Pump prices in Germany and in two synthetic twins, 2021 to 2023](outputs/figures/fig1_actual_vs_synthetic.png)

*Figure 1. Germany (black) and its synthetic twins move together until May 2022, separate during the
tax cut (shaded) and meet again for petrol in September. For diesel, the gap has already closed by
late August.*

![Pass-through estimates by method and donor pool](outputs/figures/fig4_robustness_pass_through.png)

*Figure 4. Petrol estimates from clean pools lie between 89% and 110%. Diesel estimates range from
64% to 114%. The naive benchmark (hollow diamond) lies far below all of them.*

## Why donor selection matters

A comparison country is only useful if it did nothing similar itself. In 2022 most EU countries did
something, and much of it is not visible in official tax data.

**Tax cuts.** `scripts/inspect_panel.py` measures how the tax contained in each price moved during
2022. The simple version of this test is misleading: VAT is a percentage, so the tax amount rises
whenever oil becomes more expensive. With a threshold of 3 cents per litre, it flags all ten
countries of `clean_10`, none of which changed a fuel tax between February and September 2022. After
removing this effect, the test finds real changes in **12 EU countries besides Germany**: Belgium,
Croatia, Cyprus, Czechia, Hungary, Ireland, Italy, Luxembourg, the Netherlands, Portugal, Slovenia
and Sweden. **Poland** is a further case. Its VAT cut from 23% to 8% took effect on 1 February 2022
and is therefore already part of the February baseline. For Germany, the same test reproduces the
legal cut to four decimals.

The test ends in September. **Austria** introduced a
[CO2 price](https://www.bmf.gv.at/en/topics/climate-policy/initial_nehg_2022_en.html) on 1 October
2022, one month after the German tax cut ended. It added about 8 cents per litre to the tax on
petrol and 9 cents to the tax on diesel. The estimates on this page are not affected, but from
October 2022 it lifts the `clean_10` twin in Figure 1.

**Measures that are not taxes.** These had to be found by looking at the price series and at policy
records:

| Country | What happened in 2022 | Treatment |
|---|---|---|
| France | State-funded rebate, included in the reported *pre-tax* price. Compared with `clean_10`, French pre-tax petrol prices drop by about 13 cents in the bulletin of 4 April and by another 11 cents on 5 September, just as the German tax cut ends | Only in `eu_naive_25` |
| Spain | Rebate of 20 cents per litre at the pump from April to December, not visible in the tax data | Only in `eu_naive_25` |
| Hungary | Price cap in force, in addition to its tax cut | Only in `eu_naive_25` |
| Malta | Regulated price, identical in all 126 weeks | Excluded everywhere |
| Romania, Bulgaria | Rebates at the pump from July, paid outside the tax system | Not in `clean_strict_6` |
| Greece | Diesel subsidy from April, paid outside the tax system | Not in `clean_strict_6` |
| Austria | Refinery outage, see below | Not in `clean_strict_6` |

**Austria's refinery outage.** On 3 June 2022, two days after the German tax cut began, an
[accident](https://www.omv.com/en/media/press-releases/2022/220610-update-on-the-incident-in-the-omv-schwechat-refinery)
stopped the main crude oil unit at Schwechat, Austria's only refinery. Full operation
[returned in October](https://www.omv.com/en/media/press-releases/2022/221007-omv-schwechat-refinery-is-in-full-operation).
Austrian petrol became up to 19 cents dearer than its own synthetic twin in July. Before the cut,
Austrian petrol prices had moved most like German ones, so Austria carries 71% of the weight in
`clean_10`. Its outage therefore pushes the German twin up and makes the tax cut look too effective:
petrol pass-through is 110% with Austria, 92% without it, and 94% in `clean_strict_6`.

**What remains.** `clean_strict_6` is cleaner, not perfect. Finland
[lowered its biofuel blending requirement](https://static.eurofound.europa.eu/covid19db/cases/FI-2022-28_2962.html)
from 8 July 2022, and Latvia
[suspended its own](https://eng.lsm.lv/article/economy/economy/latvia-suspends-mandatory-biofuel-blend-to-slow-price-hikes.a461449/)
from 1 July 2022, both to slow the rise in prices. Together they carry 68% of the weight in the
petrol estimate, and Finland alone carries 58% for diesel. If these measures lowered prices there,
the German twin is too cheap from July onwards and our estimates **understate** the true
pass-through.

## Timing, on-off dynamics and "rockets and feathers"

![Weekly effect of the tax cut on pump prices](outputs/figures/fig2_event_study_and_gap.png)

*Figure 2. The gap opens within the first week. It narrows in August, for petrol partly and for
diesel completely.*

Gap between Germany and its synthetic twin (demeaned SCM) in cents per litre, with pass-through in
brackets:

| Period | Petrol, `clean_strict_6` | Petrol, `clean_10` | Diesel, `clean_strict_6` | Diesel, `clean_10` |
|---|---:|---:|---:|---:|
| May (before the cut) | −1.6 | +1.0 | −1.0 | −0.6 |
| First week of June | −32.9 (94%) | −33.1 (94%) | −15.0 (90%) | −13.5 (81%) |
| June | −38.5 (110%) | −41.0 (117%) | −20.9 (125%) | −19.6 (117%) |
| July | −34.1 (97%) | −46.0 (131%) | −17.3 (103%) | −22.2 (133%) |
| August | −27.9 (79%) | −31.4 (89%) | −3.8 (23%) | −4.4 (26%) |
| First week of September | +3.9 | +3.3 | +12.3 | +11.2 |
| September | +1.6 | 0.0 | +8.4 | +3.5 |

**The effect faded in August.** In `clean_strict_6`, average pass-through falls from 103% in June
and July to 79% in August for petrol, and from 114% to 23% for diesel. August was also the month in
which low water on the Rhine disrupted fuel transport to southern and western Germany. **National
weekly prices cannot separate three explanations**: sellers may have passed on less of the tax cut,
higher transport costs may have hidden a tax cut that was still being passed on, or fuel may have
become cheaper in Finland and Latvia after their biofuel changes in July, which makes the gap look
smaller than it was. One detail points to a German supply problem: in the first week of September,
with the full tax back in place, German diesel was still 12 cents dearer than its twin. This
suggests that other costs played a part, although the Finnish measure could explain some of the gap.
It does not show how large that part was.

**No robust evidence of rockets and feathers.** If prices rose faster than they had fallen, the jump
in the first week of September would be clearly larger than the drop in the first week of June. The
answer depends on the baseline (cents per litre, demeaned SCM):

| | Drop, from May average | Jump, from August average | Difference | Drop, from 30 May | Jump, from 29 August | Difference |
|---|---:|---:|---:|---:|---:|---:|
| Petrol, `clean_strict_6` | 31.3 | 31.8 | +0.5 | 30.4 | 25.4 | −5.0 |
| Petrol, `clean_10` | 34.1 | 34.6 | +0.5 | 34.7 | 25.3 | −9.4 |
| Diesel, `clean_strict_6` | 13.9 | 16.1 | +2.1 | 13.6 | 8.2 | −5.3 |
| Diesel, `clean_10` | 12.9 | 15.6 | +2.6 | 14.0 | 5.6 | −8.4 |

Differences are calculated before rounding. Measured against monthly averages, petrol is almost
perfectly symmetric and diesel rises only 2 to 3 cents more than it fell. Measured against the last
bulletin before each change, the sign is reversed in all four rows, because part of the gap had
already closed during August. A finding that changes sign with a reasonable change of baseline is not
evidence of asymmetry.

## Inference, placebo tests and sensitivity checks

![In-space placebo test](outputs/figures/fig3_placebo_inference.png)

*Figure 3. When every donor is treated as if it had cut its tax, none shows a break as large as
Germany's. Austria (red) stands out in July because of the refinery outage.*

**Placebo countries.** The test statistic is the size of the gap during the tax cut divided by its
size before (the RMSPE ratio). Germany is ranked among all countries in the pool, and the p-value is
its rank divided by their number.

| Outcome | `clean_10`: ratio | Two-sided | One-sided | `clean_strict_6`: ratio | Two-sided | One-sided |
|---|---:|---:|---:|---:|---:|---:|
| Petrol, pump price | 17.3 | 1/11, p = 0.091 | 1/11, p = 0.091 | 10.1 | 1/7, p = 0.143 | 1/7, p = 0.143 |
| Diesel, pump price | 5.0 | 1/11, p = 0.091 | 1/11, p = 0.091 | 4.0 | 1/7, p = 0.143 | 1/7, p = 0.143 |
| Petrol, pre-tax price | 3.5 | 5/11, p = 0.455 | 5/11, p = 0.455 | 2.0 | 3/7, p = 0.429 | 2/7, p = 0.286 |
| Diesel, pre-tax price | 2.6 | 5/11, p = 0.455 | 3/11, p = 0.273 | 2.3 | 2/7, p = 0.286 | 1/7, p = 0.143 |

- **For pump prices, Germany ranks first in both pools and for both fuels.** With so few countries,
  the p-value cannot be lower than 1/11 = 0.091 or 1/7 = 0.143. Significance at 5% is impossible by
  construction, whatever the data look like. Rank 1 is the strongest result the test can give.
- **For pre-tax prices, a middling rank is what high pass-through predicts**: if sellers pass the cut
  on, their own price should not move. The one-sided test, which looks only for price *rises*, ranks
  German diesel first in `clean_strict_6`. This fits the lower pass-through for diesel.

**Placebo year.** Pretending that the cut happened in June to August 2021 gives false effects between
+0.1 and +0.6 cents per litre in three of the four pump-price tests. The largest, petrol in
`clean_strict_6`, is +2.0 cents. That is 6% of the real tax cut and has the opposite sign, but it
shows the size of error to expect.

**Leaving out one country** (demeaned SCM, `clean_10`):

| | All ten | Without Austria | Without Finland | Without Estonia |
|---|---:|---:|---:|---:|
| Petrol | 110% | 92% | 110% | 110% |
| Diesel | 87% | 79% | 91% | 87% |

Only Austria matters much. Leaving out any of the other seven changes the result by less than 0.1
percentage points.

**The March 2022 spike.** After the invasion, German prices rose much more than those of the donors,
for diesel by up to 28 cents in the week of 14 March (`clean_10` event study). This raises the
baseline and makes the later fall look larger. Leaving out March lowers the diesel DiD 2022 estimate
from 104% to 82% in `clean_10` and from 100% to 79% in `clean_strict_6`. Petrol moves less, from 100%
to 93% and from 97% to 89%.

**Reporting errors.** Some national series contain one-week dips that no neighbouring country shares.
Estonia's prices fall by 21 to 28 cents on 25 July and 21 November 2022, for both fuels. Danish petrol
falls by 26 cents on 7 June 2021. We keep the official data unchanged. Without Estonia, the
`clean_strict_6` estimate rises from 94% to 97% for petrol and stays at 79% for diesel. Denmark has
no weight in that petrol estimate.

## Limitations and scope

- **National weekly averages.** The data cannot show differences between regions, for example along
  the Rhine, or price changes within a week. Station-level data such as Tankerkönig would be needed.
- **Parallel trends fail for diesel.** The DiD models assume that Germany and the donors would have
  moved together. For the 20 weeks before the cut, an F-test rejects this for diesel in both main
  pools (p = 0.001 in `clean_10`, p = 0.011 in `clean_strict_6`). The largest deviations are in March
  2022. For petrol it does not reject in `clean_10` (p = 0.302), but it does in `clean_strict_6` (p = 0.032).
  The test ignores that prices are correlated over time and rejects too easily, so it is a warning
  and not a verdict.
- **DiD standard errors are descriptive.** With one treated country and few donors, clustered
  standard errors do not contain Germany's own shocks and are too small. They are saved in the
  tables but not used for conclusions here.
- **Few donors.** Permutation p-values cannot go below 1/11 and 1/7, and there are no valid
  confidence intervals. The range across methods is not a confidence interval either.
- **Donor policies.** The Finnish and Latvian biofuel measures remain in both main pools.
- **One unusable estimate.** For pre-tax petrol prices, the classic SCM in `clean_eurozone_7` (†)
  fails. Germany lies within the range of the donors in only 7% of the weeks before the cut, and
  Finland receives all the weight. The value is reported for completeness.
- **One policy, one summer.** The results describe prices. They do not say whether the tax cut was a
  good use of public money.

**Related research.** [Dovern et al. (2023)](https://doi.org/10.1016/j.eneco.2023.106948) reach a
similar picture with a different method: complete pass-through for petrol, less certain results for
diesel, and a decline for diesel in August.
[Kahl (2024)](https://doi.org/10.1016/j.eneco.2024.107843) finds high but incomplete pass-through for
all fuels and lower rates in southern Germany. An early
[ifo Institute study (Fuest, Neumeier and Stöhlker, 2022)](https://doi.org/10.1515/pwp-2022-0024)
also finds high pass-through, but higher for diesel than for petrol, the opposite of our order.
[Montag, Sagimuldina and Schnitzer](https://econpapers.repec.org/RePEc:ces:ceswps:_9138) study
earlier changes in German fuel taxes and show that pass-through depends on competition and on how
well drivers know prices.

## Repository structure and reproduction

```text
src/tankrabatt/
  config.py         dates, donor pools, statutory amounts, thresholds
  io.py             link discovery, download, checksums
  panel.py          workbook parser and panel construction
  validation.py     integrity rules the panel must pass
  diagnostics.py    coverage, statutory check, donor scan
  models/           DiD, synthetic control, on-off dynamics, placebo and robustness checks
  plotting.py       figures
scripts/            one script per step, see below
tests/              offline tests on synthetic workbooks and price panels
data/raw/           manifest.json with source URL and checksum (the workbook is not tracked)
data/processed/     eu_fuel_panel.parquet and .csv
outputs/tables/     every number on this page that comes from a model or test
outputs/figures/    figures 1 to 4 (PNG, 300 dpi)
```

### Install

Python 3.11 or newer is required. Windows PowerShell:

```powershell
git clone https://github.com/CanBagirhanUmit/germany-tankrabatt-causal.git
cd germany-tankrabatt-causal
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Linux or macOS (bash):

```bash
git clone https://github.com/CanBagirhanUmit/germany-tankrabatt-causal.git
cd germany-tankrabatt-causal
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

### Reproduce the results

The processed panel is part of the repository, so no download is needed. The commands are the same
in PowerShell and bash:

```bash
python scripts/inspect_panel.py   # data checks and donor scan
python scripts/run_models.py      # SCM, DiD, event study, on-off dynamics
python scripts/run_robustness.py  # placebo tests and sensitivity checks
python scripts/make_figures.py    # figures 1 to 4

ruff check .
pytest -v
```

### Rebuild the panel from fresh data (optional)

Run these two scripts first:

```bash
python scripts/fetch_data.py      # download the workbook, write data/raw/manifest.json
python scripts/build_panel.py     # parse, validate, write data/processed/
```

The Commission updates the workbook every week and may revise past values, so a fresh download can
change the results slightly. The panel is only built from a file that matches the checksum in the
manifest. If the download page changes, `fetch_data.py` accepts `--with-tax-url`,
`--without-tax-url`, `--with-tax-file` and `--without-tax-file`. Give the same value for both when
one workbook holds both price types.

### Data

All prices come from the European Commission's
[Weekly Oil Bulletin](https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en), which
reports pump prices in every EU country each Monday, with and without taxes. The panel covers all 27
EU countries, petrol (Euro-super 95) and diesel, for 126 weekly dates from 11 January 2021 to 26 June
2023: 70 before, 13 during and 43 after the tax cut. No country-week is missing.

| Column | Meaning |
|---|---|
| `date` | Reporting date (a Monday) |
| `country_code`, `country_name` | ISO-2 code and name (Greece is `GR`) |
| `is_eurozone_2022` | Used the euro throughout 2021–2023 (not Croatia, which joined in January 2023) |
| `fuel` | `petrol_95` or `diesel` |
| `price_with_tax_eur_l`, `price_ex_tax_eur_l` | EUR per litre |
| `implied_tax_eur_l` | Difference between the two prices |
| `vat_rate` | VAT rate in force, from the bulletin's own VAT sheet |
| `is_germany` | Germany indicator |
| `period` | `pre`, `treatment` (1 June to 31 August 2022) or `post` |
| `week_rel` | Calendar weeks since 6 June 2022, the first bulletin under the tax cut |

There is no bulletin around Easter and at the end of the year, so `week_rel` has gaps there. The
price without tax is calculated from the tax rates on file, not observed. On 2 January 2023 the
reported German tax rises by about 8 cents for petrol and 9 cents for diesel, and the diesel value
returns to its old level for one week on 16 January. German pre-tax prices are therefore not
comparable before and after that date. No result on this page depends on them.

## License and citation

Code: [MIT License](LICENSE), © 2026 Can Bagırhan Ümit. Price data: © European Commission, reused with
acknowledgement.

Please cite as: Can Bagırhan Ümit (2026), *Did Germany's 2022 fuel tax cut reach drivers?*,
<https://github.com/CanBagirhanUmit/germany-tankrabatt-causal>.
