-- Well universe: one row per production idpozo (all 5,164 in the 2026-10-31
-- snapshot), every criterion evaluated, and exclusion_step = the FIRST failing
-- step in the order of the stage 3 plan. A well failing several criteria is
-- counted once, under its first failing step; the full overlap is in
-- universe_exclusion_overlap (16_universe_funnel.sql).
--
-- Steps (docs/decisions.md; values in config/analysis_params.csv):
--   1 formation      formacion_norm = Vaca Muerta                     (decision 1)
--   2 SHALE          every row SHALE; all-NULL wells fail              (decision 1, 5.7)
--   3 start          first producing month >= 2013-01                 (decision 1, 5.4)
--   4 lateral        rule C lateral >= lateral_min_m                  (5.1)
--   5 oil window     GOR over the first N PRODUCING months of the usable
--                    history <= threshold; fewer than N producing months
--                    = GOR undetermined (not a gas well)                (5.2)
--   6 fit minimum    >= min_usable_months_fit fit-USABLE months in the
--                    usable history (gate 2b: usable, not producing)   (decision 1, 5.3)
--   7 hindcast       not re-frac, no long shut-in in the usable history,
--                    >= hindcast_min_usable_months_before_holdout usable
--                    months before T-11                                 (5.1, 5.3, 5.9)
-- Steps 1-6 define the FIT universe (in_fit_universe); step 7 selects the
-- hindcast set within it (in_hindcast). A well with exclusion_step = 7 is in
-- the fit universe but not in the hindcast.
--
-- Usable history and fit-usable months come from 13_well_history.sql and
-- 14_well_month_fit.sql. Materialized as a table: later stages and the funnel
-- cite it, and src/load.py checks its counts.
--
-- Written as a TABLE MACRO of the oil-window GOR threshold (5.2), as 13-14 are
-- of their thresholds: the table well_universe uses the approved threshold;
-- the stage 5 (and 6) GOR sensitivities call well_universe_for() with the
-- sensitivity values, so one copy of the universe rules serves every variant.

CREATE OR REPLACE MACRO well_universe_for(gor_threshold_arg) AS TABLE
WITH
params AS (
    SELECT
        param_text('1', 'formation_norm')                          AS formation_norm,
        param_text('1', 'sub_tipo_recurso_norm')                   AS sub_tipo_norm,
        CAST(param_text('1', 'first_producing_month_min') AS DATE) AS first_month_min,
        param_num('5.1', 'lateral_min_m')                          AS lateral_min_m,
        CAST(gor_threshold_arg AS DOUBLE)                          AS gor_threshold,
        CAST(param_num('5.2', 'gor_window_producing_months') AS INTEGER) AS gor_window,
        CAST(param_num('1', 'min_usable_months_fit') AS INTEGER)   AS min_fit_months,
        CAST(param_num('5.9', 'hindcast_min_usable_months_before_holdout') AS INTEGER) AS min_hindcast_months
),
usable AS (
    SELECT
        m.idpozo,
        count(*) FILTER (WHERE m.in_usable_history AND m.is_producing)    AS n_producing_months_usable,
        count(*) FILTER (WHERE m.is_fit_usable)                           AS n_fit_usable_months,
        count(*) FILTER (WHERE m.is_fit_usable AND m.before_holdout)      AS n_fit_usable_months_before_holdout,
        sum(m.prod_pet) FILTER (WHERE m.in_usable_history AND m.producing_month_number <= p.gor_window) AS oil_m3_gor_window,
        sum(m.prod_gas) FILTER (WHERE m.in_usable_history AND m.producing_month_number <= p.gor_window) AS gas_thousand_m3_gor_window,
        count(*) FILTER (WHERE m.in_usable_history AND m.producing_month_number <= p.gor_window)        AS n_gor_window_months
    FROM well_month_fit AS m
    CROSS JOIN params AS p
    GROUP BY m.idpozo
),
criteria AS (
    SELECT
        w.idpozo,
        w.sigla,
        w.sigla_suffix,
        w.areapermisoconcesion_norm,
        w.operator_at_first_production,
        w.first_producing_month,
        w.longitud_rama_horizontal_m,
        w.has_fracture_record,
        w.sub_tipo_recurso_values,
        h.usable_history_end_month,
        h.usable_history_end_reason,
        h.refrac_cut,
        h.has_long_shutin,
        h.fit_start_month,
        h.fit_start_producing_month_number,
        coalesce(u.n_producing_months_usable, 0)            AS n_producing_months_usable,
        coalesce(u.n_fit_usable_months, 0)                  AS n_fit_usable_months,
        coalesce(u.n_fit_usable_months_before_holdout, 0)   AS n_fit_usable_months_before_holdout,
        CASE WHEN coalesce(u.n_gor_window_months, 0) >= p.gor_window
             THEN u.gas_thousand_m3_gor_window * 1000 / u.oil_m3_gor_window
        END                                                  AS gor_window_m3_per_m3,
        -- criterion booleans (TRUE = passes); never NULL
        coalesce(w.formacion_norm = p.formation_norm, FALSE)                AS pass_formation,
        coalesce(w.sub_tipo_recurso_values = p.sub_tipo_norm, FALSE)        AS pass_shale,
        coalesce(w.first_producing_month >= p.first_month_min, FALSE)       AS pass_start,
        coalesce(w.longitud_rama_horizontal_m >= p.lateral_min_m, FALSE)    AS pass_lateral,
        coalesce(u.n_gor_window_months >= p.gor_window
                 AND u.gas_thousand_m3_gor_window * 1000 / u.oil_m3_gor_window <= p.gor_threshold,
                 FALSE)                                                     AS pass_oil_window,
        coalesce(u.n_fit_usable_months >= p.min_fit_months, FALSE)          AS pass_fit_minimum,
        (NOT h.refrac_cut AND NOT h.has_long_shutin
         AND coalesce(u.n_fit_usable_months_before_holdout, 0) >= p.min_hindcast_months) AS pass_hindcast,
        coalesce(u.n_gor_window_months, 0) >= p.gor_window                  AS gor_determined,
        coalesce(u.n_producing_months_usable, 0) >= p.min_fit_months        AS producing_meets_fit_minimum,
        p.gor_window,
        p.min_fit_months,
        p.min_hindcast_months
    FROM well_summary AS w
    JOIN well_history AS h USING (idpozo)
    CROSS JOIN params AS p
    LEFT JOIN usable AS u USING (idpozo)
)
SELECT
    c.* EXCLUDE (gor_determined, gor_window, min_fit_months, min_hindcast_months),
    CASE
        WHEN NOT c.pass_formation   THEN 1
        WHEN NOT c.pass_shale       THEN 2
        WHEN NOT c.pass_start       THEN 3
        WHEN NOT c.pass_lateral     THEN 4
        WHEN NOT c.pass_oil_window  THEN 5
        WHEN NOT c.pass_fit_minimum THEN 6
        WHEN NOT c.pass_hindcast    THEN 7
    END                                                           AS exclusion_step,
    CASE
        WHEN NOT c.pass_formation   THEN 'not Vaca Muerta'
        WHEN NOT c.pass_shale       THEN CASE WHEN c.sub_tipo_recurso_values IS NULL
                                              THEN 'sub_tipo_recurso NULL' ELSE 'not SHALE' END
        WHEN NOT c.pass_start       THEN CASE WHEN c.first_producing_month IS NULL
                                              THEN 'never produced oil (tef > 0)'
                                              ELSE 'first producing month before 2013' END
        WHEN NOT c.pass_lateral     THEN CASE WHEN NOT c.has_fracture_record THEN 'no Adjunto IV record'
                                              WHEN c.longitud_rama_horizontal_m = 0 THEN 'lateral = 0'
                                              ELSE 'lateral below minimum' END
        WHEN NOT c.pass_oil_window  THEN CASE WHEN NOT c.gor_determined
                                              THEN 'GOR undetermined (fewer than ' || c.gor_window
                                                   || ' producing months in usable history)'
                                              ELSE 'gas window (GOR above threshold)' END
        WHEN NOT c.pass_fit_minimum THEN CASE WHEN c.producing_meets_fit_minimum
                                              THEN 'fewer than ' || c.min_fit_months
                                                   || ' usable months, though ' || c.min_fit_months || '+ producing months'
                                              ELSE 'fewer than ' || c.min_fit_months
                                                   || ' usable months (and fewer than ' || c.min_fit_months || ' producing)' END
        WHEN NOT c.pass_hindcast    THEN CASE WHEN c.refrac_cut THEN 're-frac (5.1)'
                                              WHEN c.has_long_shutin THEN 'long shut-in in usable history (5.3)'
                                              ELSE 'fewer than ' || c.min_hindcast_months
                                                   || ' usable months before the holdout' END
    END                                                           AS exclusion_reason,
    (c.pass_formation AND c.pass_shale AND c.pass_start AND c.pass_lateral
     AND c.pass_oil_window AND c.pass_fit_minimum)                AS in_fit_universe,
    (c.pass_formation AND c.pass_shale AND c.pass_start AND c.pass_lateral
     AND c.pass_oil_window AND c.pass_fit_minimum AND c.pass_hindcast) AS in_hindcast
FROM criteria AS c;

CREATE OR REPLACE TABLE well_universe AS
SELECT * FROM well_universe_for(param_num('5.2', 'gor_threshold_m3_per_m3'));
