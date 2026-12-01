-- PROVISIONAL until decision 5.x (stage 3): one fracture row per idpozo.
--
-- Rule C (approved by the author in the stage 2 plan, docs/plans/stage-2-plan.md):
-- the EARLIEST job wins. Order: fecha_inicio_fractura ascending with NULLs
-- LAST, then the lowest id_base_fractura_adjiv. The well's columns (lateral,
-- stages, sand, water, dates) all come from that one job; nothing is summed
-- or mixed across jobs.
--
-- Why the earliest job:
-- * production decline is driven by the original completion;
-- * when one campaign is reported as two jobs, or a job is resubmitted, the
--   earliest row carries the right lateral (same lateral in both rows);
-- * "latest wins" would give a later re-frac's lateral to a well that has been
--   producing for years, and summing would double-count resubmissions.
-- Known limitation: for a campaign split across two jobs, cantidad_fracturas,
-- sand and water are those of the first part only. Only the lateral is used
-- downstream (EUR per 1,000 m), and it is the same in both parts.
--
-- Flags carried so stage 3 can see what the rule hides:
-- * n_fracture_rows: job rows for this idpozo in Adjunto IV;
-- * later_job_start: the start of the FIRST job that starts more than
--   later_job_gap_days (decision 5.1, config/analysis_params.csv) after the
--   well's first job, i.e. the re-frac of 5.1 rule 4 (NULL if none). Usable
--   history ends the month before it (13_well_history.sql). With three or more
--   jobs this is not necessarily the last job (code review F1, 2026-11-30);
-- * has_later_job: later_job_start is not NULL (a possible re-frac, which can
--   also change the decline shape). Equivalent to "the last job starts more
--   than later_job_gap_days after the first", the definition used before F1;
-- * lateral_differs: the idpozo's rows report more than one distinct lateral.
-- Laterals of 0 are passed through unchanged: the valid-lateral rule is stage 3.

CREATE OR REPLACE VIEW fracture_per_well AS
WITH later_job AS (
    SELECT
        j.idpozo,
        min(j.fecha_inicio_fractura) AS later_job_start
    FROM fracture_job AS j
    JOIN fracture_well_diagnostics AS d USING (idpozo)
    WHERE date_diff('day', d.first_start, j.fecha_inicio_fractura) > param_num('5.1', 'later_job_gap_days')
    GROUP BY j.idpozo
),
ranked AS (
    SELECT
        *,
        row_number() OVER (
            PARTITION BY idpozo
            ORDER BY fecha_inicio_fractura ASC NULLS LAST,
                     id_base_fractura_adjiv ASC NULLS LAST
        ) AS job_rank
    FROM fracture_job
)
SELECT
    r.* EXCLUDE (job_rank),
    d.n_rows                                       AS n_fracture_rows,
    l.later_job_start IS NOT NULL                  AS has_later_job,
    d.n_distinct_laterals > 1                      AS lateral_differs,
    l.later_job_start
FROM ranked AS r
JOIN fracture_well_diagnostics AS d USING (idpozo)
LEFT JOIN later_job AS l USING (idpozo)
WHERE r.job_rank = 1;
