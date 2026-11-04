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
-- * has_later_job: another job starts more than later_job_gap_days (decision
--   5.1, config/analysis_params.csv; provisional) after the first (possible
--   re-frac, which can also change the decline shape);
-- * lateral_differs: the idpozo's rows report more than one distinct lateral.
-- Laterals of 0 are passed through unchanged: the valid-lateral rule is stage 3.

CREATE OR REPLACE VIEW fracture_per_well AS
WITH ranked AS (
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
    coalesce(d.days_first_to_last_start > param_num('5.1', 'later_job_gap_days'), FALSE) AS has_later_job,
    d.n_distinct_laterals > 1                      AS lateral_differs
FROM ranked AS r
JOIN fracture_well_diagnostics AS d USING (idpozo)
WHERE r.job_rank = 1;
