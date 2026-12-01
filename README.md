# Vaca Muerta Decline Analysis

How much oil does a horizontal Vaca Muerta well produce over its life, and how far can that estimate be trusted? A decline-curve analysis of 1,471 oil wells in Argentina's main shale play, using public monthly production data, with an out-of-sample test of the forecasts.

**Status:** complete for the data snapshot of 2026-10-31. Detailed results: [`reports/findings.md`](reports/findings.md).

## The question

> How much oil does a typical horizontal Vaca Muerta oil-window well recover (EUR, P10/P50/P90, per 1,000 m of lateral), how does it vary by concession area, and how accurate is that EUR when the last 12 months of history are hidden and forecast?

Public dashboards show how much each well has produced so far. They don't show how much a well will produce in total, how uncertain that number is, or how well such a forecast holds up against data it hasn't seen. This project answers those three questions with a physical decline model fitted to every well, stated uncertainty, and a test on held-out data.

## The answer, in short

A few terms first. **EUR** (estimated ultimate recovery) is a well's total oil over its life: what it has produced plus a forecast of the rest, here up to 30 years. The **lateral** is the horizontal section of the well; longer laterals produce more, so EUR is often divided by lateral length to compare wells. **P10 / P50 / P90** follow the petroleum convention: **P10 is the high case** (only 10% of wells do better), **P50 the median**, **P90 the low case**. Numbers in brackets are 95% bootstrap intervals: the range the statistic would plausibly take with a different sample of wells.

Every number below comes from a saved file in this repository. [`docs/readme_numbers.md`](docs/readme_numbers.md) lists, for each one, the file and column it comes from and the sentence of [`reports/findings.md`](reports/findings.md) that reports it.

- **A typical well (P50) recovers about 57,000 m³ of oil per 1,000 m of lateral**: P10 98,658, P50 57,195, P90 30,432 m³ [P50 interval 55,467–58,639], over 1,094 wells with an accepted fit and a median lateral of 2,509 m. Per well, without normalizing, the P50 is 134,677 m³ (about 847,000 barrels). *Source:* [`reports/eur/eur_percentiles.csv`](reports/eur/eur_percentiles.csv) (`sensitivity = base`, `population = base`, `group = All areas`). Each well's EUR is the oil already produced plus the forecast of its fitted decline curve, divided by its lateral; the P-values are percentiles across the 1,094 wells ([5.15](docs/decisions.md#515-eur-per-well-populations-and-sensitivity-mechanics), [5.18](docs/decisions.md#518-uncertainty-percentile-method-bootstrap-fixed-b-propagation)).
  - *Caveat:* this is a forecast from production data, **not a reserves estimate**. Across wells, the median share of EUR that is still forecast is 0.49; for wells with under two years of usable data it is 0.64.
  - *Caveat:* oil does not grow in proportion to lateral length. Within areas, EUR scales with lateral to the power **0.77 (0.65–0.88)**: doubling the lateral adds about 70% more oil, not 100%. Figures per 1,000 m therefore favour short laterals.
- **Areas differ, but they are not like-for-like.** The P50 per 1,000 m ranges from 42,280 m³ (Coirón Amargo Sur Oeste) to 63,408 m³ (Bajada del Palo Oeste); Loma Campana, the largest area, has 62,168 [58,979–65,074]. The areas differ in median lateral (2,107 to 3,000 m), in how many wells started in 2021 or later (45% to 94%), in history length and in the share of wells whose fit was rejected. No ranking of areas, and no claim about rock quality or operators, follows from these numbers.
- **Forecasting 12 hidden months (a hindcast).** The last 12 months of data (2025-09 to 2026-08) were hidden from 811 eligible wells, the model was refitted on the rest, and its forecast was compared with what actually happened. On the 633 wells whose truncated fit passed the quality rules:
  - **Bias:** counted over the days the wells actually produced, the model under-forecast the median well by about 4–5% (median log ratio −0.046 [−0.077, −0.008]; total oil −4.3%). The under-forecast sits in wells with 2–4 years of history.
  - **Per-well scatter:** a typical well's 12-month forecast is off by a factor of about 1.23 either way. A naive benchmark that assumes the last rate continues is off by the same amount, but it over-forecasts on average (+0.108). **The model removes the benchmark's bias, not its scatter.**
  - **Downtime:** assuming every day of the year is a producing day, the model over-forecasts (+0.051; total +8.8%). Without the wells shut in during the hidden year it is unbiased (−0.001). Lost producing days, not the decline model, explain the gap.
  - Intervals here use a **pad bootstrap**: wells drilled from the same surface location (a pad) share operations and errors, so the resampling draws whole pads, not single wells (237 pads).
- **Adding 12 months barely moves the typical EUR estimate.** With the hidden year added back, the median well's EUR changes by +0.6% (median log ratio +0.006 [0.000, +0.016]), less than the effect of the 20-year-horizon or terminal-decline assumptions. It moves more in wells with 2–4 years of history and about +9% where a fixed decline exponent is replaced by a fitted one. This measures **stability, not accuracy**: a model can be stable and wrong.
- **What could not be tested.** Twelve months reach only the early decline. The terminal decline and the 30-year horizon are assumptions that no hindcast here can check, and for the median well about half of the 30-year forecast falls on that terminal decline. The hidden year is a single year, the hindcast set has no well that started in 2024–2025, and the youngest wells (12–23 months of usable history, forecast with a fixed decline exponent) are not in it.

## Figures

All figures: units in m³; P10 = high case, P90 = low case; source Secretaría de Energía (CC-BY 4.0), snapshot 2026-10-31.

**EUR per 1,000 m of lateral by area group.** Each dot is a well, coloured by history length; lines are P10 / P50 / P90 with their bootstrap intervals. The spread mixes real differences between wells with each well's forecast error.

![EUR per 1,000 m by group](reports/figures/stage5_eur_by_group.png)

**Per 1,000 m vs per well.** The same wells, P50 per 1,000 m of lateral on the left and P50 per well on the right. The order of the areas changes when you stop normalizing, because their laterals differ. This figure is descriptive, not a ranking of areas.

![P50 EUR per 1,000 m and per well](reports/figures/stage7_eur_per_well_vs_per_1000m.png)

**Hindcast, summed over wells.** The black line is the oil the 633 wells actually produced in the hidden year. The model on actual producing days (blue, solid) runs just below it; the flat benchmark (orange) runs above. Dashed lines assume no downtime.

![Hindcast cumulative](reports/figures/stage6_cumulative.png)

**Hindcast error per well, by history length.** Each box holds the middle half of the wells; whiskers reach the 10th and 90th percentiles of the error (log of forecast over actual, positive = over-forecast). The model (blue) is centred nearer zero than the benchmark (orange) in every group. The boxes are about as wide, except at 96+ months (30 wells), where the model's spread is much larger. The 18–23 group comes from the 18-month sensitivity set (fixed `b`).

![Hindcast error by history length](reports/figures/stage6_error_by_history.png)

More figures in [`reports/figures/`](reports/figures/): the type curves by area ([`stage5_type_curves.png`](reports/figures/stage5_type_curves.png)), the EUR revision when 12 months are added ([`stage6_eur_revision.png`](reports/figures/stage6_eur_revision.png)), EUR vs lateral ([`stage5_eur_vs_lateral.png`](reports/figures/stage5_eur_vs_lateral.png)) and the sensitivities ([`stage5_sensitivity.png`](reports/figures/stage5_sensitivity.png)).

## Method

| Stage | What it does | Main output |
|---|---|---|
| 1. Ingest | Downloads the production and fracture files and records each snapshot (URL, date, size, SHA-256, rows) | [`data/manifest.csv`](data/manifest.csv) |
| 2. Load | Loads the CSVs into DuckDB as published, types and joins them in SQL, measures grain and joins; filters nothing | DuckDB database, [`reports/stage2_load_diagnostics.csv`](reports/stage2_load_diagnostics.csv) |
| 3. Profile | Evidence for every data-quality rule; builds the usable history of each well, the well universe and the exclusion funnel | [`reports/profile/`](reports/profile/), decisions 5.1–5.9 |
| 4. Fit | Fits a decline model to each of the 1,471 wells; accepts or rejects each fit by rules written before fitting | [`reports/fit/`](reports/fit/), decisions 5.10–5.14 |
| 5. EUR and type curves | EUR per well, P10/P50/P90 per 1,000 m by area with bootstrap intervals, type curves, every committed sensitivity | [`reports/eur/`](reports/eur/), decisions 5.15–5.19 |
| 6. Hindcast | Hides the last 12 months, refits the frozen model, compares forecasts with actuals; measures how much EUR moves | [`reports/hindcast/`](reports/hindcast/), decisions 5.20–5.25 |
| 7. Report | This README, the summary figure, the findings | [`reports/findings.md`](reports/findings.md) |

Key modelling choices (each with its evidence in [`docs/decisions.md`](docs/decisions.md)):
- **Wells:** Vaca Muerta, shale, first production from 2013, lateral of at least 500 m, oil window by gas-oil ratio, at least 12 usable months ([5.1–5.4](docs/decisions.md#5-analytical-conventions)). Every excluded well is counted by reason in a funnel (5,164 → 1,471).
- **Model:** modified hyperbolic Arps: a hyperbolic decline that switches to an exponential terminal decline (`Dmin` = 8% per year) so the forecast cannot stay flat forever ([5.10](docs/decisions.md#510-decline-model-loss-function-and-optimizer), [5.12](docs/decisions.md#512-terminal-decline-dmin)).
- **Fit:** robust least squares on the log of oil rate per producing day, on cumulative producing time, so shut-in days don't look like decline ([5.3](docs/decisions.md#53-time-axis-rate-and-anomalous-months), [5.10](docs/decisions.md#510-decline-model-loss-function-and-optimizer)).
- **Short histories:** with 12–23 usable months the decline exponent `b` cannot be estimated, so it is fixed at 1.06 and the effect of other values is reported ([5.11b](docs/decisions.md#511b-short-histories-fixed-b), [5.18](docs/decisions.md#518-uncertainty-percentile-method-bootstrap-fixed-b-propagation)).
- **EUR:** observed oil plus the forecast to 30 producing years from first production or an economic limit of 1 m³ per day ([5.13](docs/decisions.md#513-eur-horizon-and-economic-limit), [5.15](docs/decisions.md#515-eur-per-well-populations-and-sensitivity-mechanics)).
- **Rejection:** fit-quality rules written before any fit was run; 376 of 1,471 fits (25.6%) are rejected, kept, and reported by reason, area and start year, with results shown with and without them ([5.14](docs/decisions.md#514-fit-quality-metrics-and-rejection-rule)).
- **Rules come from data-quality evidence, never from results.** Every threshold lives once in [`config/analysis_params.csv`](config/analysis_params.csv). The hindcast tested a frozen model; nothing was tuned on its errors ([5.20–5.25](docs/decisions.md#520-hindcast-comparison-and-naive-benchmark)).

## Limitations: what this does not show

- **Not reserves.** EUR here is a statistical forecast from production data. There is no pressure, fluid (PVT) or completion-design data beyond the preliminary fracture records, and no economics.
- **Normalization is not neutral.** EUR grows with lateral to the power 0.77 (0.65–0.88), and the effect is concentrated in wells from 2021 on. Comparing EUR per 1,000 m across areas with different lateral mixes inherits that.
- **The long-term forecast is untested.** The 12-month hindcast tests the early decline. The terminal decline and the 30-year horizon are assumptions; a 20-year horizon alone lowers the P50 by 7.7%, and `Dmin` at 5% or 10% moves it by about ±4%.
- **Young wells are mostly forecast**, with a fixed decline exponent; a coherent shift of that exponent moves some area P50s by up to about ±20%.
- **One holdout year, no 2024–2025 wells in the hindcast set.** Accuracy on young wells cannot be assumed from it.
- **The "actual producing days" comparison uses information from the hidden year** (how many days each well produced), so it isolates decline error but is not a forecast that could have been made in advance. The full-uptime comparison is shown next to it.
- **Rejected fits are a selection.** Rejection is uneven by area (2.6% to 62.8% among areas with at least 20 wells) and higher in 2021–2024 wells; with rejected wells included, the all-areas P50 per 1,000 m is 4.0% lower.
- **The spread across wells is not pure well-to-well variability.** It includes each well's forecast error, by an amount not measured here.
- **Area results are descriptive.** Some areas rest on 7–18 pads, and with many cells some intervals exclude zero by chance.
- **One snapshot.** Late filings and corrections in later snapshots will change the numbers.

## How the work was verified

- **Within the pipeline.** 87 unit tests on synthetic data (`python -m unittest discover -s tests`), including tests of the SQL rules on small synthetic databases built through the real `sql/` files ([`tests/sql_harness.py`](tests/sql_harness.py)). Control totals fail loudly: row counts before and after every join, the exclusion funnel, EUR = observed + forecast, and the hindcast inputs equal to the full history cut at the holdout; a failed check stops the run. For this report the whole pipeline was rebuilt from the raw files of the snapshot, and every report file came out byte-identical except the two figure footers edited in stage 7.
- **Separate verification.** A recomputation from the raw data on 17 seeded wells, written from the decisions only and without reading `src/` ([`checks/independent_check.py`](checks/independent_check.py), results in [`checks/independent_check_results.csv`](checks/independent_check_results.csv)), matches the saved usable histories and fit points exactly and the EUR and hindcast volumes within 5e-5 relative. A code review against every decision ([`docs/reviews/code-review.md`](docs/reviews/code-review.md)) made ten findings, all addressed, none changing a fit, EUR or hindcast result; one funnel cell for wells outside Vaca Muerta changed and is documented.
- **Not verified separately:** the ingest and load code beyond type casts and fracture de-duplication, the evidence-only scripts, the figures' drawing, the fixed-`b` and type-curve numbers, and the GOR sensitivity universes.

## Reproduce

Requires Windows PowerShell and Python 3.13 (the `py` launcher). Run everything from the repository root.

```powershell
# Environment (once)
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

# Stage 1: download today's snapshot into data/raw/ and record it in data/manifest.csv.
# Skip this to rebuild an existing snapshot: a new download is a new snapshot with different numbers.
.venv\Scripts\python src\ingest.py

# Stages 2-6, in this order. load.py rebuilds the database from scratch and DROPS the fit and EUR
# tables, so fit.py and everything after it must be re-run after every load.py.
.venv\Scripts\python src\load.py --snapshot 2026-10-31   # stage 2 (+ stage 3 rule tables)    ~20 s
.venv\Scripts\python src\profile_data.py                 # stage 3 evidence and figures        ~1 min
.venv\Scripts\python src\fit.py                          # stage 4                             ~40 s
.venv\Scripts\python src\type_curves.py                  # stage 5                             ~3.5 min
.venv\Scripts\python src\run_hindcast.py                 # stage 6                             ~3.5 min
.venv\Scripts\python src\report_figures.py               # stage 7 summary figure (saved CSVs)  ~5 s

# Evidence behind the gate decisions (already saved in reports/; optional)
.venv\Scripts\python src\fit_evidence.py                 # after fit.py                        ~3 min
.venv\Scripts\python src\eur_evidence.py                 # after type_curves.py                ~15 s
.venv\Scripts\python src\lateral_quality.py              # after type_curves.py                ~5 s
.venv\Scripts\python src\hindcast_evidence.py            # after type_curves.py                ~15 s

# Checks
.venv\Scripts\python -m unittest discover -s tests -v
.venv\Scripts\python checks\independent_check.py         # needs the raw production file       ~5 s
```

I measured these times during the stage 7 rebuild on my Windows laptop; the whole sequence took about 13 minutes.

**Which data the numbers refer to.** `data/raw/` and the database are not versioned: the files are large and the sources are updated over time (the fracture file daily). Every number in this repository refers to the **2026-10-31 snapshot** recorded in [`data/manifest.csv`](data/manifest.csv), with each file's download URL, source modification date, size, SHA-256 and row count. The saved outputs of that snapshot are in [`reports/`](reports/), so the results can be read without re-running anything.

To rebuild the same numbers you need the same files. Check a file against the manifest with:

```powershell
Get-FileHash data\raw\production_unconventional_2026-10-31.csv -Algorithm SHA256   # compare with the sha256 column
```

`load.py` also verifies size and SHA-256 against the manifest and refuses a mismatch. Downloading today gives a new snapshot, and new numbers; its control totals have to be re-checked.

## Repository layout

```
LICENSE                     MIT license for the code (the data is CC-BY 4.0)
requirements.txt            pinned Python dependencies
config/analysis_params.csv  every rule threshold, keyed by decision
data/manifest.csv           snapshot record of each download (data/raw/ and data/processed/ are not versioned)
sql/                        cleaning, rules and aggregation (DuckDB), run in name order by load.py
src/                        Python: ingest, load, fitting, EUR, hindcast, figures
tests/                      unit tests on synthetic data, incl. SQL rule tests (sql_harness.py)
checks/                     separate recomputation from the raw data on a seeded sample of wells
notebooks/                  empty: everything runs from src/
reports/findings.md         results by stage: observations, inferences, hypotheses, uncertainty
reports/figures/            saved figures
reports/profile/            stage 3 evidence and the exclusion funnel
reports/fit/                stage 4 per-well fits, fit funnel, sensitivity and gate evidence
reports/eur/                stage 5 EUR per well, percentiles by group, type curves, sensitivities
reports/hindcast/           stage 6 per-well hindcast, error summaries, EUR revision
reports/stage2_load_diagnostics.csv  grain, join and data-quality measurements of the snapshot
docs/decisions.md           scope, method and every analytical decision with its evidence
docs/plans/                 approved stage plans and gate evidence
docs/reviews/               code review against the decisions
docs/readme_numbers.md      source file and column of every number in this README
docs/status.md              what each stage built and measured
```

## Data and attribution

Source: **Secretaría de Energía de la Nación (Argentina)**, open-data portal [datos.energia.gob.ar](https://datos.energia.gob.ar), licensed [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/). Also listed on [datos.gob.ar](https://datos.gob.ar).

- **Production:** [Producción de petróleo y gas por pozo](https://datos.energia.gob.ar/dataset/produccion-de-petroleo-y-gas-por-pozo), resource "Producción de Pozos de Gas y Petróleo No Convencional" (`b5b58cdc-9e07-41f9-b392-fb9ec68b0725`). Monthly oil, gas, water and producing days per well. Field dictionary: [datosenergia/produccion-de-petroleo-y-gas-por-pozo](https://github.com/datosenergia/produccion-de-petroleo-y-gas-por-pozo), pinned at commit `595c090`.
- **Fracture data:** [Datos de fractura de pozos de hidrocarburos (Adjunto IV)](https://datos.energia.gob.ar/dataset/datos-de-fractura-de-pozos-adjunto-iv), resource `2280ad92-6ed3-403e-a095-50139863ab0d`. Lateral length and fracture jobs per well; updated daily and flagged as preliminary.

The data were transformed (typed, filtered, aggregated, modelled) as described above; the results are this project's, not the Secretaría's.

## Stack and license

Python 3.13 with pandas, NumPy, SciPy and matplotlib; SQL on DuckDB, no server. All versions pinned in [`requirements.txt`](requirements.txt).

Code: [MIT License](LICENSE). Data: CC-BY 4.0, Secretaría de Energía (see above); the MIT license does not apply to the data.
