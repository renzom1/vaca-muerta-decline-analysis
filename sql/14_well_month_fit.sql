-- Fit view of the monthly series (decision 5.3): which months a decline fit
-- may use, and the fit time axis. One row per production row (no filtering);
-- months are flagged, never deleted, so volumes stay complete.
--
-- Fit time axis (5.3): cumulative EFFECTIVE time since the first producing
-- month, in months:
--     t_eff_months = (sum of tef in earlier months + tef / 2) / days_per_month
-- (mid-month convention). tef is capped at the days in the month, so a month
-- reporting tef above the calendar cannot add time. Shut-in months add no
-- time, so the decline is not stretched over shut-ins. Forecasts made on this
-- axis assume the well produces every day (tef = days in the month).
-- NULL before the first producing month.
--
-- A month is fit-usable when ALL hold (first failing one = fit_exclusion_reason):
--   1 within the usable history (13_well_history.sql: T, re-frac, long shut-in)
--   2 producing: tef > 0 and prod_pet > 0 (tef = 0, oil with tef = 0 and
--     gas-only months are not)
--   3 no negative volume
--   4 tef not above the days in the month
--   5 tef / days in month >= min_tef_fraction_fit
--   6 on or after the fit start (peak within the first producing months)
-- Usable months are what 5.9 and funnel steps 6-7 count.
--
-- Written as a TABLE MACRO whose argument is the NAME of a usable-history
-- table (read with query_table): the main view uses well_history; the stage 4
-- long shut-in sensitivity passes a history built by well_history_for() with
-- the sensitivity threshold. One copy of the month rules serves both.

CREATE OR REPLACE MACRO well_month_fit_for(history_table) AS TABLE
WITH
params AS (
    SELECT
        param_num('5.3', 'days_per_month')       AS days_per_month,
        param_num('5.3', 'min_tef_fraction_fit') AS min_tef_fraction,
        CAST(param_text('5.5', 'last_complete_month') AS DATE)       AS t_month,
        CAST(param_num('1', 'hindcast_holdout_months') AS INTEGER)  AS holdout_months
),
base AS (
    SELECT
        m.*,
        h.usable_history_end_month,
        h.fit_start_month,
        m.period_month <= h.usable_history_end_month                  AS in_usable_history,
        -- effective days that count toward the time axis
        CASE WHEN m.period_month >= m.first_producing_month
             THEN least(greatest(coalesce(m.tef, 0), 0), m.days_in_month)
        END                                                           AS effective_days
    FROM well_month AS m
    JOIN query_table(history_table) AS h USING (idpozo)
)
SELECT
    b.*,
    CASE WHEN b.effective_days IS NOT NULL THEN
        (sum(b.effective_days) OVER (PARTITION BY b.idpozo ORDER BY b.period_month
                                     ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
         - b.effective_days / 2) / p.days_per_month
    END                                                               AS t_eff_months,
    b.period_month <= (p.t_month - to_months(p.holdout_months))::DATE AS before_holdout,
    CASE
        WHEN NOT b.in_usable_history                       THEN 'outside usable history'
        WHEN NOT b.is_producing                            THEN 'not producing (tef = 0 or no oil)'
        WHEN b.flag_negative_volume                        THEN 'negative volume'
        WHEN b.flag_tef_above_days                         THEN 'tef above days in month'
        WHEN b.tef_fraction < p.min_tef_fraction           THEN 'tef below minimum fraction'
        WHEN b.fit_start_month IS NULL
          OR b.period_month < b.fit_start_month            THEN 'before fit start (ramp-up)'
    END                                                               AS fit_exclusion_reason,
    (b.in_usable_history AND b.is_producing AND NOT b.flag_negative_volume
     AND NOT b.flag_tef_above_days AND b.tef_fraction >= p.min_tef_fraction
     AND b.fit_start_month IS NOT NULL AND b.period_month >= b.fit_start_month) AS is_fit_usable
FROM base AS b
CROSS JOIN params AS p;

CREATE OR REPLACE VIEW well_month_fit AS
SELECT * FROM well_month_fit_for('well_history');
