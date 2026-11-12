-- Evidence cross-tabs for the stage 3 decisions (phase A). These views only
-- aggregate; src/profile.py exports them to reports/profile/ and computes the
-- distributions and figures. Nothing here applies a TBD rule.
--
-- Evidence population ("candidate wells"): wells that pass the criteria
-- already agreed in decision 1 (formation, SHALE, first producing month from
-- 2013), read from analysis_params. Wells with sub_tipo_recurso NULL on some
-- rows count as SHALE if any of their rows says SHALE; the two Vaca Muerta
-- wells with NULL rows are examined separately (ev_null_subtipo_wells). The
-- TBD rules (valid lateral, oil window, month treatment) are what this
-- evidence is for, so they are not applied.

CREATE OR REPLACE VIEW ev_candidate_wells AS
SELECT
    w.*,
    CASE
        WHEN w.longitud_rama_horizontal_m IS NULL THEN '0 no fracture record'
        WHEN w.longitud_rama_horizontal_m = 0     THEN '1 lateral = 0'
        WHEN w.longitud_rama_horizontal_m < 300   THEN '2 (0, 300) m'
        WHEN w.longitud_rama_horizontal_m < 1000  THEN '3 [300, 1000) m'
        WHEN w.longitud_rama_horizontal_m < 2000  THEN '4 [1000, 2000) m'
        WHEN w.longitud_rama_horizontal_m < 3000  THEN '5 [2000, 3000) m'
        WHEN w.longitud_rama_horizontal_m < 4000  THEN '6 [3000, 4000) m'
        ELSE                                           '7 >= 4000 m'
    END AS lateral_bucket
FROM well_summary AS w
WHERE w.formacion_norm = param_text('1', 'formation_norm')
  AND contains('|' || coalesce(w.sub_tipo_recurso_values, '') || '|',
               '|' || param_text('1', 'sub_tipo_recurso_norm') || '|')
  AND w.first_producing_month >= CAST(param_text('1', 'first_producing_month_min') AS DATE);

-- Lateral bucket x sigla suffix (adjustment 4: corroboration only).
CREATE OR REPLACE VIEW ev_lateral_by_suffix AS
SELECT
    lateral_bucket,
    count(*)                                         AS wells,
    count(*) FILTER (WHERE sigla_suffix = 'h')       AS suffix_h,
    count(*) FILTER (WHERE sigla_suffix = 'd')       AS suffix_d,
    count(*) FILTER (WHERE sigla_suffix = 'i')       AS suffix_i,
    count(*) FILTER (WHERE sigla_suffix = 'st')      AS suffix_st,
    count(*) FILTER (WHERE sigla_suffix IS NULL)     AS suffix_none,
    count(*) FILTER (WHERE sigla_suffix NOT IN ('h', 'd', 'i', 'st')) AS suffix_other
FROM ev_candidate_wells
GROUP BY lateral_bucket
ORDER BY lateral_bucket;

-- What wells in each lateral bucket look like in production.
CREATE OR REPLACE VIEW ev_lateral_group_profile AS
SELECT
    lateral_bucket,
    count(*)                                                        AS wells,
    round(avg((tipopozo_at_first_production = 'petrolífero')::INTEGER), 3) AS share_petrolifero,
    round(avg((tipopozo_at_first_production = 'gasífero')::INTEGER), 3)    AS share_gasifero,
    median(first_producing_year)                                     AS median_first_year,
    min(first_producing_year)                                        AS min_first_year,
    max(first_producing_year)                                        AS max_first_year,
    round(median(peak12_oil_rate_m3_per_day), 1)                     AS median_peak12_oil_rate_m3_per_day,
    round(median(oil_m3_first12_complete), 0)                        AS median_oil_m3_first12,
    round(median(n_producing_months), 0)                             AS median_producing_months,
    count(DISTINCT areapermisoconcesion_norm)                        AS n_areas,
    count(DISTINCT operator_at_first_production)                     AS n_operators
FROM ev_candidate_wells
GROUP BY lateral_bucket
ORDER BY lateral_bucket;

-- Timing of the (earliest) recorded fracture job vs first production.
CREATE OR REPLACE VIEW ev_frac_timing AS
SELECT
    CASE
        WHEN months_frac_start_to_first_production IS NULL THEN '0 no fracture record'
        WHEN months_frac_start_to_first_production < -12   THEN '1 job > 12 months after first production'
        WHEN months_frac_start_to_first_production < 0     THEN '2 job 1-12 months after first production'
        WHEN months_frac_start_to_first_production <= 3    THEN '3 job 0-3 months before first production'
        WHEN months_frac_start_to_first_production <= 12   THEN '4 job 4-12 months before first production'
        ELSE                                                    '5 job > 12 months before first production'
    END                                            AS timing_bucket,
    count(*)                                       AS wells,
    count(*) FILTER (WHERE longitud_rama_horizontal_m > 0) AS wells_lateral_gt0,
    count(*) FILTER (WHERE has_later_job)          AS wells_has_later_job
FROM ev_candidate_wells
GROUP BY timing_bucket
ORDER BY timing_bucket;

-- Fracture records that need a rule: multi-row, differing laterals,
-- duplicates, impossible dates. One row per candidate well with any issue.
CREATE OR REPLACE VIEW ev_fracture_issue_wells AS
SELECT
    idpozo, sigla, sigla_suffix, areapermisoconcesion_norm, first_producing_month,
    longitud_rama_horizontal_m, n_fracture_rows, has_later_job, lateral_differs,
    frac_n_exact_duplicate_rows, frac_has_end_before_start, frac_has_date_after_snapshot,
    fecha_inicio_fractura, fecha_fin_fractura, months_frac_start_to_first_production
FROM ev_candidate_wells
WHERE n_fracture_rows > 1 OR lateral_differs OR frac_n_exact_duplicate_rows > 0
   OR frac_has_end_before_start OR frac_has_date_after_snapshot
ORDER BY idpozo;

-- Anomalous months in candidate wells, rows and wells, split early (first 12
-- producing months, by calendar month on production) vs later.
CREATE OR REPLACE VIEW ev_month_flags AS
WITH m AS (
    SELECT wm.*, (wm.month_on_production BETWEEN 1 AND 12) AS is_early
    FROM well_month AS wm
    WHERE wm.idpozo IN (SELECT idpozo FROM ev_candidate_wells)
),
f AS (
    UNPIVOT (
        SELECT idpozo, is_early, flag_tef_zero_inside_life, flag_tef_above_days,
               flag_oil_without_tef, flag_tef_without_oil, flag_negative_volume
        FROM m
    )
    ON flag_tef_zero_inside_life, flag_tef_above_days, flag_oil_without_tef,
       flag_tef_without_oil, flag_negative_volume
    INTO NAME flag VALUE is_set
)
SELECT
    flag,
    count(*) FILTER (WHERE is_set)                         AS rows_flagged,
    count(*) FILTER (WHERE is_set AND is_early)            AS rows_flagged_months_1_12,
    count(DISTINCT idpozo) FILTER (WHERE is_set)           AS wells_flagged,
    (SELECT count(*) FROM m)                               AS rows_total,
    (SELECT count(*) FROM ev_candidate_wells)              AS wells_total
FROM f
GROUP BY flag
ORDER BY flag;

-- Recent calendar months: completeness of the latest months of the snapshot.
-- Filing lag = days from the end of the reported month to fechaingreso.
CREATE OR REPLACE VIEW ev_recent_months AS
WITH
last_month AS (SELECT max(period_month) AS m FROM production),
new_wells AS (
    SELECT first_producing_month AS period_month, count(*) AS wells_first_producing_here
    FROM well_summary
    WHERE first_producing_month IS NOT NULL
    GROUP BY first_producing_month
),
monthly AS (
SELECT
    p.period_month,
    count(*)                                                         AS rows_all_wells,
    count(*) FILTER (WHERE p.prod_pet > 0)                           AS wells_oil_gt0_all,
    count(*) FILTER (WHERE p.formacion_norm = param_text('1', 'formation_norm')) AS rows_vm,
    count(*) FILTER (WHERE p.formacion_norm = param_text('1', 'formation_norm')
                       AND p.prod_pet > 0)                           AS wells_oil_gt0_vm,
    round(sum(p.prod_pet), 0)                                        AS oil_m3_all,
    round(sum(p.prod_pet) FILTER (WHERE p.formacion_norm = param_text('1', 'formation_norm')), 0)
                                                                     AS oil_m3_vm,
    median(date_diff('day', last_day(p.period_month), p.fechaingreso::DATE)) AS median_filing_lag_days,
    quantile_cont(date_diff('day', last_day(p.period_month), p.fechaingreso::DATE), 0.9)
                                                                     AS p90_filing_lag_days,
    max(p.fechaingreso)                                              AS max_fechaingreso
FROM production AS p
CROSS JOIN last_month AS lm
WHERE p.period_month > lm.m - INTERVAL 36 MONTH
GROUP BY p.period_month
)
SELECT m.*, coalesce(n.wells_first_producing_here, 0) AS wells_first_producing_here
FROM monthly AS m
LEFT JOIN new_wells AS n USING (period_month)
ORDER BY m.period_month;

-- Filing lag by period year over the whole file (how late rows typically arrive).
CREATE OR REPLACE VIEW ev_filing_lag AS
SELECT
    year(period_month)                                                     AS period_year,
    count(*)                                                               AS rows,
    quantile_cont(date_diff('day', last_day(period_month), fechaingreso::DATE), 0.5)  AS p50_lag_days,
    quantile_cont(date_diff('day', last_day(period_month), fechaingreso::DATE), 0.9)  AS p90_lag_days,
    quantile_cont(date_diff('day', last_day(period_month), fechaingreso::DATE), 0.99) AS p99_lag_days,
    round(avg((date_diff('day', last_day(period_month), fechaingreso::DATE) > 60)::INTEGER), 4)
                                                                           AS share_lag_gt_60_days,
    round(avg(rectificado::INTEGER), 4)                                    AS share_rectificado
FROM production
GROUP BY period_year
ORDER BY period_year;

-- Candidate wells per area, with history length (producing months and span).
CREATE OR REPLACE VIEW ev_area_summary AS
SELECT
    areapermisoconcesion_norm,
    count(*)                                                    AS candidate_wells,
    count(*) FILTER (WHERE longitud_rama_horizontal_m > 0)      AS wells_lateral_gt0,
    count(*) FILTER (WHERE longitud_rama_horizontal_m > 0 AND n_producing_months >= 12) AS wells_lateral_gt0_12m,
    count(*) FILTER (WHERE longitud_rama_horizontal_m > 0 AND n_producing_months >= 36) AS wells_lateral_gt0_36m,
    quantile_cont(n_producing_months, 0.1)                      AS producing_months_q10,
    median(n_producing_months)                                  AS producing_months_median,
    quantile_cont(n_producing_months, 0.9)                      AS producing_months_q90,
    median(producing_span_months)                               AS span_months_median,
    min(first_producing_year)                                   AS first_year_min,
    max(first_producing_year)                                   AS first_year_max,
    count(DISTINCT operator_at_first_production)                AS n_operators_at_first_production
FROM ev_candidate_wells
GROUP BY areapermisoconcesion_norm
ORDER BY candidate_wells DESC, areapermisoconcesion_norm;  -- name breaks ties: stable output

-- Operator at first production per area (secondary-split feasibility).
CREATE OR REPLACE VIEW ev_area_operator AS
SELECT
    areapermisoconcesion_norm,
    operator_at_first_production,
    count(*)                                                    AS candidate_wells,
    count(*) FILTER (WHERE longitud_rama_horizontal_m > 0 AND n_producing_months >= 12) AS wells_lateral_gt0_12m,
    count(*) FILTER (WHERE n_operators > 1)                     AS wells_operator_changed
FROM ev_candidate_wells
GROUP BY ALL
ORDER BY areapermisoconcesion_norm, candidate_wells DESC, operator_at_first_production;

-- Vaca Muerta wells with NULL sub_tipo_recurso on some rows (decision item 8).
CREATE OR REPLACE VIEW ev_null_subtipo_wells AS
SELECT
    w.idpozo, w.sigla, w.sigla_suffix, w.areapermisoconcesion_norm, w.sub_tipo_recurso_values,
    w.n_rows_sub_tipo_null, w.n_rows, w.first_row_month, w.first_producing_month,
    w.last_row_month, w.n_producing_months, w.has_fracture_record, w.frac_subtipo_reservorio_norm,
    w.longitud_rama_horizontal_m, w.gor_first6_m3_per_m3, w.tipopozo_at_first_production,
    w.operator_at_first_production,
    (SELECT min(period_month) FROM production AS p
      WHERE p.idpozo = w.idpozo AND p.sub_tipo_recurso IS NULL) AS first_null_month,
    (SELECT max(period_month) FROM production AS p
      WHERE p.idpozo = w.idpozo AND p.sub_tipo_recurso IS NULL) AS last_null_month
FROM well_summary AS w
WHERE w.formacion_norm = param_text('1', 'formation_norm')
  AND w.n_rows_sub_tipo_null > 0
ORDER BY w.idpozo;

-- Left-censoring: Vaca Muerta wells whose first row is the file's first month.
CREATE OR REPLACE VIEW ev_left_censoring AS
SELECT
    count(*)                                                        AS vm_wells_starting_at_file_start,
    count(*) FILTER (WHERE first_producing_month IS NULL)           AS of_which_never_producing,
    count(*) FILTER (WHERE first_producing_month = first_row_month) AS of_which_producing_in_first_row,
    count(*) FILTER (WHERE first_producing_month >= CAST(param_text('1', 'first_producing_month_min') AS DATE))
                                                                    AS of_which_first_producing_from_2013,
    count(*) FILTER (WHERE has_fracture_record)                     AS of_which_with_fracture_record,
    count(*) FILTER (WHERE longitud_rama_horizontal_m > 0)          AS of_which_lateral_gt0
FROM well_summary
WHERE formacion_norm = param_text('1', 'formation_norm')
  AND starts_at_file_start;

-- Coordinates of candidate wells: x must be a longitude and y a latitude in
-- the Neuquén basin, which spans roughly longitude -71.5 .. -66 and latitude
-- -40.5 .. -34 (it reaches southern Mendoza). A descriptive range, not a rule.
CREATE OR REPLACE VIEW ev_coordinates AS
SELECT
    count(*)                                                        AS candidate_wells,
    min(coordenadax) AS x_min, max(coordenadax) AS x_max,
    min(coordenaday) AS y_min, max(coordenaday) AS y_max,
    count(*) FILTER (WHERE NOT (coordenadax BETWEEN -71.5 AND -66
                                AND coordenaday BETWEEN -40.5 AND -34)) AS wells_outside_basin_range,
    count(*) FILTER (WHERE coordenadax > -50 AND coordenaday < -50) AS wells_swapped_xy,
    string_agg(DISTINCT provincia, ', ' ORDER BY provincia)         AS provinces
FROM ev_candidate_wells;

-- Hydrocarbon production before the first OIL month: Vaca Muerta wells
-- (any start year) by how many months gas came before oil. Long gaps mean the
-- oil-based time axis starts late for that well (decision 5.3 evidence).
CREATE OR REPLACE VIEW ev_gas_before_oil AS
SELECT
    CASE
        WHEN first_producing_month IS NULL       THEN '0 never produces oil (tef > 0)'
        WHEN months_hydrocarbon_before_oil = 0   THEN '1 oil from the first month'
        WHEN months_hydrocarbon_before_oil <= 3  THEN '2 gas 1-3 months before oil'
        WHEN months_hydrocarbon_before_oil <= 12 THEN '3 gas 4-12 months before oil'
        ELSE                                          '4 gas > 12 months before oil'
    END                                                         AS bucket,
    count(*)                                                    AS vm_wells,
    count(*) FILTER (WHERE idpozo IN (SELECT idpozo FROM ev_candidate_wells)) AS candidate_wells,
    count(*) FILTER (WHERE longitud_rama_horizontal_m > 0)      AS vm_wells_lateral_gt0
FROM well_summary
WHERE formacion_norm = param_text('1', 'formation_norm')
GROUP BY bucket
ORDER BY bucket;
