-- Fracture diagnostics per idpozo: MEASURES what the job-level data looks like,
-- decides nothing. The valid-lateral rule and the treatment of wells with
-- several jobs are stage 3 decisions (decision 5.x); this view is their evidence.
--
-- Patterns seen in the 2026-10-31 snapshot among Vaca Muerta idpozo with two
-- rows: one campaign reported as two jobs (same lateral), exact or near-exact
-- resubmissions, a second job ~5 years later with a different lateral
-- (re-frac / re-completion?), and both rows with lateral 0.
--
-- "After snapshot" compares with the fracture file's download date in
-- snapshot_log (written by src/load.py), not with today's date, so the result
-- does not change when the database is queried later.

CREATE OR REPLACE VIEW fracture_well_diagnostics AS
WITH
snapshot AS (
    SELECT snapshot_date FROM snapshot_log WHERE source = 'fracture'
),
exact_dups AS (
    -- Rows repeating another row of the same idpozo on the fields that define
    -- a job (lateral, stages, dates, water). Counted as extra copies.
    SELECT idpozo, sum(n - 1) AS n_exact_duplicate_rows
    FROM (
        SELECT idpozo, count(*) AS n
        FROM fracture_job
        GROUP BY idpozo, longitud_rama_horizontal_m, cantidad_fracturas,
                 fecha_inicio_fractura, fecha_fin_fractura, agua_inyectada_m3
    )
    WHERE n > 1
    GROUP BY idpozo
)
SELECT
    j.idpozo,
    count(*)                                                    AS n_rows,
    coalesce(any_value(d.n_exact_duplicate_rows), 0)            AS n_exact_duplicate_rows,
    count(DISTINCT j.formacion_productiva_norm)                 AS n_formations,
    count(DISTINCT j.longitud_rama_horizontal_m)                AS n_distinct_laterals,
    count(DISTINCT j.longitud_rama_horizontal_m)
        FILTER (WHERE j.longitud_rama_horizontal_m > 0)         AS n_distinct_positive_laterals,
    min(j.longitud_rama_horizontal_m)
        FILTER (WHERE j.longitud_rama_horizontal_m > 0)         AS lateral_min_pos,
    max(j.longitud_rama_horizontal_m)                           AS lateral_max,
    bool_or(j.longitud_rama_horizontal_m = 0)                   AS has_zero_lateral,
    bool_or(j.longitud_rama_horizontal_m IS NULL)               AS has_null_lateral,
    min(j.fecha_inicio_fractura)                                AS first_start,
    -- Descriptive only. The re-frac date of 5.1 rule 4 is NOT the last start but the first
    -- start more than later_job_gap_days after first_start: fracture_per_well.later_job_start
    -- (06; code review F1, 2026-11-30).
    max(j.fecha_inicio_fractura)                                AS last_start,
    date_diff('day', min(j.fecha_inicio_fractura),
                     max(j.fecha_inicio_fractura))              AS days_first_to_last_start,
    coalesce(bool_or(j.fecha_fin_fractura < j.fecha_inicio_fractura), FALSE)
                                                                AS has_end_before_start,
    coalesce(bool_or(j.fecha_inicio_fractura > s.snapshot_date
                  OR j.fecha_fin_fractura   > s.snapshot_date), FALSE)
                                                                AS has_date_after_snapshot
FROM fracture_job AS j
CROSS JOIN snapshot AS s
LEFT JOIN exact_dups AS d USING (idpozo)
GROUP BY j.idpozo;
