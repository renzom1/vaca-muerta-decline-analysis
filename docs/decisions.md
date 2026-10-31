# Decisions

Scope, method and analytical decisions, with justification. Numbered; never renumber.

## 1. Analytical question and scope

**Date:** 2026-10-30. **Status:** agreed with the author.

**Question:** How much oil does a typical horizontal Vaca Muerta oil-window well recover (EUR, P10/P50/P90, per 1,000 m of lateral), how does it vary by concession area, and how accurate is that EUR when the last 12 months of history are hidden and forecast?

- **Fluid:** oil only, oil-window wells (classified by GOR). Gas-window wells and gas forecasts are a possible extension.
- **Grouping:** concession area (`areapermisoconcesion`) as the main split, because location (geology) is expected to matter more than operator; operator as a secondary split within areas that have several. Grouping only by operator would confound operator with location.
- **Wells:** Vaca Muerta, SHALE, horizontal, first production from 2013; at least 12 producing months to fit, 36 to enter the hindcast.
- **Out of scope:** reservoir modeling (no pressure data), economics, reserves classification, comparisons of completion design across start-year cohorts (possible extension; it mixes completion and location effects).

## 2. Stack

Python (pandas, scipy, matplotlib) and SQL on DuckDB, no server. SQL for cleaning, filtering and aggregation; Python for fitting, statistics and figures. Notebooks narrate and call `src/`; they hold no logic of their own.

## 3. Language

English for documentation, filenames and code, consistent with the author's data-warehouse project and readable by international reviewers. Source column names stay as published.

## 4. Data source and versioning

Official datasets of the Secretaría de Energía, hosted on its open-data portal datos.energia.gob.ar (the primary source) and mirrored on datos.gob.ar (CC-BY 4.0): unconventional production by well, and fracture data (Adjunto IV, preliminary, updated daily). Raw CSVs and the DuckDB file are not versioned (size, and the sources change); each download is recorded in `data/manifest.csv` (URL, date, size, SHA-256) so results can be tied to a snapshot. Third-party dashboards such as VacaData are used only as cross-checks.

## 5. Analytical conventions

The baseline conventions are listed in [CLAUDE.md](../CLAUDE.md#analytical-conventions-mandatory). Items marked *TBD* there are decided during profiling (stage 3) and recorded here as 5.1, 5.2, ... with the evidence that supports them, before they are used:

- valid lateral length rule and fracture de-duplication;
- oil-window GOR threshold and window;
- treatment of low-`tef` and choked early months;
- model bounds (`b`), terminal decline `Dmin`, EUR horizon and economic-limit rate;
- minimum wells per area for a type curve.
