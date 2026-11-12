-- Shut-in episodes and restart behaviour: evidence for the long shut-in part of
-- decision 5.3 (requested by the author at gate 2). Describes only; no rule.
--
-- Episode: the gap between two consecutive PRODUCING months (tef > 0 AND
-- prod_pet > 0) of a well. shutin_months = calendar months strictly between
-- them, so a gap covers months with tef = 0, months with tef > 0 but no oil,
-- and months with no row at all. Wells that stop for good have no episode
-- (no restart to observe).
--
-- Rates are prod_pet / tef (m3 per effective day) on producing months:
-- * rate_before: median of the last 3 producing months before the gap;
-- * rate_after_1_3: median of the first 3 producing months after restart;
-- * rate_after_first: the first month after restart (flush);
-- * rate_after_7_12: median of producing months 7-12 after restart, to see
--   whether a restart jump decays back to the pre-shut-in trend.
-- On the cumulative-effective-time axis (approved in 5.3) shut-in time adds no
-- time, so with no pressure build-up the restart rate would continue the
-- pre-shut-in trend (ratio near 1, slightly below because of the decline over
-- the 3-month windows).

CREATE OR REPLACE VIEW well_shutin_episode AS
WITH
prod AS (
    SELECT
        idpozo,
        period_month,
        producing_month_number,
        lag(period_month) OVER w           AS prev_producing_month,
        lag(producing_month_number) OVER w AS prev_producing_month_number
    FROM well_month
    WHERE is_producing
    WINDOW w AS (PARTITION BY idpozo ORDER BY period_month)
),
episodes AS (
    SELECT
        idpozo,
        prev_producing_month                                     AS last_month_before,
        period_month                                             AS restart_month,
        date_diff('month', prev_producing_month, period_month) - 1 AS shutin_months,
        prev_producing_month_number                              AS producing_months_before
    FROM prod
    WHERE date_diff('month', prev_producing_month, period_month) > 1
),
rates AS (
    SELECT
        e.idpozo,
        e.restart_month,
        median(m.oil_rate_m3_per_day) FILTER (WHERE m.producing_month_number
            BETWEEN e.producing_months_before - 2 AND e.producing_months_before)      AS rate_before,
        count(*) FILTER (WHERE m.producing_month_number
            BETWEEN e.producing_months_before - 2 AND e.producing_months_before)      AS n_months_before,
        median(m.oil_rate_m3_per_day) FILTER (WHERE m.producing_month_number
            BETWEEN e.producing_months_before + 1 AND e.producing_months_before + 3)  AS rate_after_1_3,
        max(m.oil_rate_m3_per_day) FILTER (WHERE m.producing_month_number
            = e.producing_months_before + 1)                                           AS rate_after_first,
        median(m.oil_rate_m3_per_day) FILTER (WHERE m.producing_month_number
            BETWEEN e.producing_months_before + 7 AND e.producing_months_before + 12) AS rate_after_7_12,
        count(*) FILTER (WHERE m.producing_month_number
            BETWEEN e.producing_months_before + 7 AND e.producing_months_before + 12) AS n_months_after_7_12
    FROM episodes AS e
    JOIN well_month AS m
      ON m.idpozo = e.idpozo
     AND m.producing_month_number BETWEEN e.producing_months_before - 2
                                      AND e.producing_months_before + 12
    GROUP BY e.idpozo, e.restart_month
)
SELECT
    e.*,
    r.rate_before,
    r.n_months_before,
    r.rate_after_first,
    r.rate_after_1_3,
    r.rate_after_7_12,
    r.n_months_after_7_12,
    r.rate_after_1_3  / nullif(r.rate_before, 0) AS ratio_after_1_3_to_before,
    r.rate_after_first / nullif(r.rate_before, 0) AS ratio_after_first_to_before,
    CASE WHEN r.n_months_after_7_12 >= 3
         THEN r.rate_after_7_12 / nullif(r.rate_before, 0) END AS ratio_after_7_12_to_before
FROM episodes AS e
JOIN rates AS r USING (idpozo, restart_month);

-- Shut-in length distribution among candidate wells (episodes and wells).
CREATE OR REPLACE VIEW ev_shutin_length AS
WITH e AS (
    SELECT *,
        CASE
            WHEN shutin_months = 1   THEN '1 month'
            WHEN shutin_months = 2   THEN '2 months'
            WHEN shutin_months <= 5  THEN '3-5 months'
            WHEN shutin_months <= 11 THEN '6-11 months'
            WHEN shutin_months <= 23 THEN '12-23 months'
            ELSE                          '24+ months'
        END AS length_bucket,
        CASE
            WHEN shutin_months = 1   THEN 1
            WHEN shutin_months = 2   THEN 2
            WHEN shutin_months <= 5  THEN 3
            WHEN shutin_months <= 11 THEN 4
            WHEN shutin_months <= 23 THEN 5
            ELSE                          6
        END AS bucket_order
    FROM well_shutin_episode
    WHERE idpozo IN (SELECT idpozo FROM ev_candidate_wells)
),
longest AS (
    SELECT idpozo, max(shutin_months) AS longest FROM e GROUP BY idpozo
)
SELECT
    e.bucket_order,
    e.length_bucket,
    count(*)                                                  AS episodes,
    count(DISTINCT e.idpozo)                                  AS wells_with_episode,
    count(DISTINCT e.idpozo) FILTER (WHERE e.shutin_months = l.longest) AS wells_whose_longest_is_here,
    (SELECT count(*) FROM ev_candidate_wells)                 AS candidate_wells
FROM e
JOIN longest AS l USING (idpozo)
GROUP BY e.bucket_order, e.length_bucket
ORDER BY e.bucket_order;
