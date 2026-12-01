-- Usable history and fit start per well (decisions 5.1, 5.3, 5.5). One row per
-- production idpozo.
--
-- usable_history_end_month = the earliest of:
--   * T = last_complete_month (5.5);
--   * the month before a re-frac job (has_later_job, 5.1);
--   * the last producing month before the first LONG shut-in: a gap of at
--     least long_shutin_months calendar months between producing months whose
--     restart falls within the history allowed by T and the re-frac (5.3).
--     A well still shut in at T has no restart, so no cut: its holdout months
--     simply count zero volume (5.9).
-- fit_start_month: the month of the highest oil rate within the first
-- peak_search_producing_months producing months of the usable history (5.3),
-- searched only among months that pass the tef criteria of 5.3 (tef fraction
-- >= min_tef_fraction_fit, tef not above the days in the month), so a noisy
-- low-tef month cannot set the start of the fit.
--
-- Written as TABLE MACROS, so other uses apply exactly the same rules instead of
-- a copy of the logic:
--   * well_history_asof(long_shutin_months, end_month): the usable history as it
--     would be built with data up to end_month only. Stage 6 (hindcast) uses
--     end_month = T - 12: usable history, long shut-ins and the fit start are then
--     recomputed without the holdout months.
--   * well_history_for(long_shutin_months) = well_history_asof(..., T): the
--     committed long shut-in sensitivity (5.3; stage 4) and the main table.
-- Only the end month differs; no rule changes. (The shut-in episodes and re-frac
-- dates come from the full data; a long shut-in counts only if its restart is
-- on or before end_month, and a re-frac only if it cuts before end_month.)
--
-- well_history is materialized as a table: every later view (fit months,
-- universe, funnel) depends on it, and stage 4 reads it.

CREATE OR REPLACE MACRO well_history_asof(long_shutin_months_arg, end_month_arg) AS TABLE
WITH
params AS (
    SELECT
        CAST(end_month_arg AS DATE)                                       AS t_month,
        CAST(long_shutin_months_arg AS INTEGER)                           AS long_shutin_months,
        CAST(param_num('5.3', 'peak_search_producing_months') AS INTEGER) AS peak_search_months,
        param_num('5.3', 'min_tef_fraction_fit')                         AS min_tef_fraction
),
refrac AS (
    -- 5.1 rule 4: the re-frac is the FIRST job starting more than later_job_gap_days after
    -- the first job (fracture_per_well.later_job_start), not the last job (code review F1).
    SELECT
        w.idpozo,
        coalesce(w.has_later_job, FALSE) AS refrac_cut,
        CASE WHEN w.has_later_job
             THEN (date_trunc('month', f.later_job_start) - INTERVAL 1 MONTH)::DATE
        END                              AS refrac_end_month
    FROM well_summary AS w
    LEFT JOIN fracture_per_well AS f USING (idpozo)
),
before_shutin_rule AS (
    SELECT r.*, least(p.t_month, coalesce(r.refrac_end_month, p.t_month)) AS end_before_shutin_rule
    FROM refrac AS r CROSS JOIN params AS p
),
long_shutins AS (
    SELECT
        e.idpozo,
        count(*)                AS n_long_shutins,
        min(e.last_month_before) AS long_shutin_end_month,   -- last producing month before the first one
        max(e.shutin_months)    AS longest_long_shutin_months
    FROM well_shutin_episode AS e
    JOIN before_shutin_rule AS b USING (idpozo)
    CROSS JOIN params AS p
    WHERE e.shutin_months >= p.long_shutin_months
      AND e.restart_month <= b.end_before_shutin_rule
    GROUP BY e.idpozo
),
ends AS (
    SELECT
        b.idpozo,
        b.refrac_cut,
        b.refrac_end_month,
        b.end_before_shutin_rule                AS end_before_shutin_rule_month,  -- T or re-frac only
        l.idpozo IS NOT NULL                    AS has_long_shutin,
        coalesce(l.n_long_shutins, 0)           AS n_long_shutins,
        l.long_shutin_end_month,
        l.longest_long_shutin_months,
        least(b.end_before_shutin_rule,
              coalesce(l.long_shutin_end_month, b.end_before_shutin_rule)) AS usable_history_end_month,
        CASE
            WHEN l.long_shutin_end_month IS NOT NULL
             AND l.long_shutin_end_month < b.end_before_shutin_rule THEN 'long shut-in (5.3)'
            WHEN b.refrac_cut AND b.refrac_end_month < p.t_month   THEN 're-frac (5.1)'
            ELSE 'T (5.5)'
        END                                     AS usable_history_end_reason
    FROM before_shutin_rule AS b
    CROSS JOIN params AS p
    LEFT JOIN long_shutins AS l USING (idpozo)
),
peak AS (
    -- Ties on the peak rate go to the EARLIEST month (code review F3): the struct orders by
    -- rate, then by the negated producing-month number. arg_max alone picks an arbitrary row
    -- among ties. The rate is never NULL here (is_producing implies tef > 0).
    SELECT
        m.idpozo,
        arg_max(m.period_month,
                {'rate': m.oil_rate_m3_per_day, 'earlier': -m.producing_month_number}) AS fit_start_month,
        arg_max(m.producing_month_number,
                {'rate': m.oil_rate_m3_per_day, 'earlier': -m.producing_month_number}) AS fit_start_producing_month_number,
        max(m.oil_rate_m3_per_day)                               AS peak_oil_rate_m3_per_day
    FROM well_month AS m
    JOIN ends AS e USING (idpozo)
    CROSS JOIN params AS p
    WHERE m.is_producing
      AND m.period_month <= e.usable_history_end_month
      AND m.producing_month_number <= p.peak_search_months
      AND m.tef_fraction >= p.min_tef_fraction
      AND NOT m.flag_tef_above_days
    GROUP BY m.idpozo
)
SELECT
    e.*,
    p.fit_start_month,
    p.fit_start_producing_month_number,
    p.peak_oil_rate_m3_per_day
FROM ends AS e
LEFT JOIN peak AS p USING (idpozo);

CREATE OR REPLACE MACRO well_history_for(long_shutin_months_arg) AS TABLE
SELECT * FROM well_history_asof(long_shutin_months_arg, CAST(param_text('5.5', 'last_complete_month') AS DATE));

CREATE OR REPLACE TABLE well_history AS
SELECT * FROM well_history_for(param_num('5.3', 'long_shutin_months'));
