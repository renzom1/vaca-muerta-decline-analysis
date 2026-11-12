-- Exclusion funnel of the well universe, counted in idpozo and in production
-- rows. Each well is counted once, under its FIRST failing step
-- (well_universe.exclusion_step), so the steps reconcile:
--     wells_out(step k) = wells_in(step k) - wells_excluded(step k)
--     wells_in(step k)  = wells_out(step k - 1)
-- src/load.py checks both, and that step 0 equals the stage 2 totals.
-- Step 6 out = the fit universe; step 7 out = the hindcast set (a subset of
-- the fit universe, not a further exclusion from it).
--
-- rows_out_all: all production rows of the wells still in after the step.
-- rows_out_usable: their rows within the usable history (T, re-frac, long
-- shut-in), the rows later stages can use.

CREATE OR REPLACE TABLE universe_funnel AS
WITH
steps AS (
    SELECT * FROM (VALUES
        (0, 'all production idpozo'),
        (1, 'Vaca Muerta'),
        (2, 'SHALE'),
        (3, 'first producing month from 2013'),
        (4, 'valid lateral (5.1)'),
        (5, 'oil window (5.2)'),
        (6, 'usable months for a fit (5.3) = fit universe'),
        (7, 'hindcast eligibility (5.9) = hindcast set')
    ) AS s(step_number, step_name)
),
rows_per_well AS (
    SELECT
        u.idpozo,
        u.exclusion_step,
        count(*)                                                             AS rows_all,
        count(*) FILTER (WHERE p.period_month <= u.usable_history_end_month) AS rows_usable
    FROM well_universe AS u
    JOIN production AS p USING (idpozo)
    GROUP BY u.idpozo, u.exclusion_step
),
per_step AS (
    SELECT
        s.step_number,
        s.step_name,
        count(r.idpozo) FILTER (WHERE r.exclusion_step IS NULL OR r.exclusion_step > s.step_number) AS wells_out,
        count(r.idpozo) FILTER (WHERE r.exclusion_step = s.step_number)                              AS wells_excluded,
        sum(r.rows_all) FILTER (WHERE r.exclusion_step IS NULL OR r.exclusion_step > s.step_number)::BIGINT    AS rows_out_all,
        sum(r.rows_usable) FILTER (WHERE r.exclusion_step IS NULL OR r.exclusion_step > s.step_number)::BIGINT AS rows_out_usable
    FROM steps AS s
    CROSS JOIN rows_per_well AS r
    GROUP BY s.step_number, s.step_name
),
reasons AS (
    SELECT exclusion_step AS step_number,
           string_agg(exclusion_reason || ': ' || n, '; ' ORDER BY n DESC, exclusion_reason) AS exclusion_reasons
    FROM (SELECT exclusion_step, exclusion_reason, count(*) AS n
          FROM well_universe WHERE exclusion_step IS NOT NULL GROUP BY ALL)
    GROUP BY exclusion_step
)
SELECT
    p.step_number,
    p.step_name,
    p.wells_out + p.wells_excluded       AS wells_in,
    p.wells_excluded,
    p.wells_out,
    p.rows_out_all,
    p.rows_out_usable,
    coalesce(r.exclusion_reasons, '')    AS exclusion_reasons
FROM per_step AS p
LEFT JOIN reasons AS r USING (step_number)
ORDER BY p.step_number;

-- All failing criteria per well, so the first-failing-step ordering does not
-- hide overlaps: one row per combination of failed criteria, Vaca Muerta wells.
CREATE OR REPLACE TABLE universe_exclusion_overlap AS
SELECT
    NOT pass_shale        AS fails_shale,
    NOT pass_start        AS fails_start,
    NOT pass_lateral      AS fails_lateral,
    NOT pass_oil_window   AS fails_oil_window,
    NOT pass_fit_minimum  AS fails_fit_minimum,
    NOT pass_hindcast     AS fails_hindcast,
    count(*)              AS wells,
    min(exclusion_step)   AS counted_at_step
FROM well_universe
WHERE pass_formation
GROUP BY ALL
ORDER BY wells DESC, fails_shale, fails_start, fails_lateral, fails_oil_window,
         fails_fit_minimum, fails_hindcast;
