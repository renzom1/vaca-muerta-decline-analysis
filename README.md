# Vaca Muerta Decline Analysis

Decline curve analysis of horizontal shale-oil wells in Vaca Muerta (Neuquén Basin, Argentina) using public, well-level monthly production data.

> **Status:** ingest, load, profiling and decline fitting done (snapshot 2026-10-31). A modified hyperbolic Arps decline was fitted to all **1,471** oil-window horizontal wells in the universe: **1,095** fits are accepted and 376 rejected by quality rules written before fitting (kept and reported, not dropped). EUR per well, P10/P50/P90 of EUR per 1,000 m of lateral by area (with bootstrap intervals) and type curves are done, with every committed sensitivity alongside. EUR is a production-data forecast, not a reserves estimate. One well whose lateral is contradicted by its production is left out of the per-1,000 m figures (decision 5.19); per-well results are shown with and without it. The hindcast is done: hiding the last 12 months (2025-09 to 2026-08) and refitting, the frozen model under-forecasts accepted wells by about 4–5% at the median on effective production time (pad-bootstrap interval excluding zero). It over-forecasts calendar volumes when downtime is ignored. Adding those 12 months moves a typical well's EUR estimate by under 1% at the median, less than the stage 5 horizon and terminal-decline sensitivities (stability, not accuracy), with larger moves in young wells. The final report is next. Results so far: [reports/findings.md](reports/findings.md).

## Question

How much oil does a typical horizontal Vaca Muerta oil-window well recover (EUR, P10/P50/P90, per 1,000 m of lateral), how does it vary by concession area, and how accurate is that EUR when the last 12 months of history are hidden and forecast?

Public dashboards already show where the wells are and how much they produce. This project adds a physical decline model fitted per well, EUR distributions with their uncertainty, and an out-of-sample test of the forecasts.

## Method (planned)

1. **Ingest:** download the official datasets and record each snapshot (date, SHA-256).
2. **Load:** load into DuckDB; clean and join production with fracture data in SQL.
3. **Profile:** coverage, control totals, data-quality rules (duplicates, zero laterals, shut-ins).
4. **Fit:** modified hyperbolic Arps per well (bounded `b`, terminal exponential decline), on rates per effective producing day.
5. **Type curves:** EUR per 1,000 m of lateral and P10/P50/P90 type curves by concession area.
6. **Hindcast:** hide the last 12 months, forecast them, measure error and bias.
7. **Report:** figures and findings, separating observations, inferences, hypotheses and uncertainty.

Percentiles follow the petroleum convention: P10 = high case, P90 = low case.

## Limitations

It's a production-data analysis, not a reservoir study. That means no pressure or PVT data, and fracture data is preliminary. EUR figures are statistical forecasts, they are not reserves.

## Repository layout

```
data/raw/          downloaded CSVs (not versioned)
data/processed/    DuckDB database (not versioned)
data/manifest.csv  snapshot record of each download
requirements.txt   pinned Python dependencies
config/            analysis_params.csv: every rule threshold, keyed by decision
sql/               cleaning and aggregation views
src/               Python: fitting, statistics, figures
notebooks/         narrative notebooks calling src/
reports/figures/   saved figures
reports/profile/   stage 3 evidence tables (CSV), incl. the exclusion funnel
reports/fit/       stage 4 per-well fits (well_fit.csv), fit funnel, sensitivity and gate 2 evidence
reports/eur/       stage 5 EUR per well, P10/P50/P90 by group, type curves, sensitivities, gate 2 evidence
reports/hindcast/  stage 6 per-well hindcast, error summaries (model vs flat benchmark), funnel, gate 2 evidence
tests/             unit tests on synthetic data (python -m unittest discover -s tests)
reports/findings.md
reports/stage2_load_diagnostics.csv  grain, join and data-quality measurements of the loaded snapshot
docs/decisions.md  scope and method decisions
docs/plans/        approved stage plans
docs/status.md     what each finished stage built and measured
```

## Data

Source: Secretaría de Energía de la Nación (Argentina), open-data portal [datos.energia.gob.ar](https://datos.energia.gob.ar), also listed on [datos.gob.ar](https://datos.gob.ar). Licensed [CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/).

- [Producción de petróleo y gas por pozo (Capítulo IV)](https://datos.energia.gob.ar/dataset/produccion-de-petroleo-y-gas-por-pozo), resource "Producción de Pozos de Gas y Petróleo No Convencional". Field dictionary: [datosenergia/produccion-de-petroleo-y-gas-por-pozo](https://github.com/datosenergia/produccion-de-petroleo-y-gas-por-pozo).
- [Datos de fractura de pozos de hidrocarburos (Adjunto IV)](https://datos.energia.gob.ar/dataset/datos-de-fractura-de-pozos-adjunto-iv), daily-updated, preliminary.

Every result refers to a specific snapshot. [`data/manifest.csv`](data/manifest.csv) records, for each downloaded file, the download URL, the source's last-modified date, the download time, the size, the SHA-256 and the row count.

## Reproduce

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python src\ingest.py     # stage 1: download today's snapshot into data/raw/
.venv\Scripts\python src\load.py       # stage 2: build data/processed/vaca_muerta.duckdb
.venv\Scripts\python src\profile_data.py  # stage 3: profile evidence and figures (read-only)
```

## Stack

Python (pandas, scipy, matplotlib) · DuckDB (SQL)
