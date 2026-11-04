-- Per-well monthly series with the CLAUDE.md time axis and rate, and flags
-- that DESCRIBE anomalous months. Evidence only (stage 3, phase A): no month
-- is excluded or altered here; the treatment of each flag is decision 5.3.
--
-- Definitions (stage 3 plan, adjustment 3a):
-- * producing month: tef > 0 AND prod_pet > 0.
-- * first_producing_month: the well's first producing month. Months before it
--   (zero-oil or tef = 0 rows) are kept, with month_on_production <= 0.
-- * month_on_production: CALENDAR months since the first producing month
--   (1 = first producing month), whether or not the well produced in between.
-- * producing_month_number: count of PRODUCING months up to and including this
--   one (NULL on non-producing months). "12 producing months" counts these.
--   Both are reported because shut-ins make them diverge.
-- * oil_rate_m3_per_day = prod_pet / tef (m3 per effective day), only when
--   tef > 0. gas_rate_m3_per_day converts prod_gas from thousand m3 to m3.
-- All rows of `production` are kept (one row per idpozo x month; stage 2
-- found no duplicated keys).

CREATE OR REPLACE VIEW well_month AS
WITH base AS (
    SELECT
        idpozo,
        period_month,
        prod_pet,
        prod_gas,
        prod_agua,
        tef,
        day(last_day(period_month))           AS days_in_month,
        coalesce(tef > 0 AND prod_pet > 0, FALSE) AS is_producing,
        empresa_norm,
        tipopozo_norm,
        fechaingreso
    FROM production
),
bounds AS (
    SELECT
        idpozo,
        min(period_month) FILTER (WHERE is_producing) AS first_producing_month,
        max(period_month) FILTER (WHERE is_producing) AS last_producing_month
    FROM base
    GROUP BY idpozo
)
SELECT
    b.*,
    bo.first_producing_month,
    bo.last_producing_month,
    b.tef / b.days_in_month                                   AS tef_fraction,
    CASE WHEN b.tef > 0 THEN b.prod_pet / b.tef END           AS oil_rate_m3_per_day,
    CASE WHEN b.tef > 0 THEN b.prod_gas * 1000 / b.tef END    AS gas_rate_m3_per_day,
    date_diff('month', bo.first_producing_month, b.period_month) + 1
                                                              AS month_on_production,
    CASE WHEN b.is_producing THEN
        sum(b.is_producing::INTEGER) OVER (
            PARTITION BY b.idpozo ORDER BY b.period_month
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
    END                                                       AS producing_month_number,
    -- Flags (descriptive; thresholds for "low tef" are decided in 5.3, so the
    -- raw tef_fraction is exposed instead of a flag):
    coalesce(b.tef = 0
             AND b.period_month > bo.first_producing_month
             AND b.period_month < bo.last_producing_month, FALSE)  AS flag_tef_zero_inside_life,
    coalesce(b.tef > b.days_in_month, FALSE)                  AS flag_tef_above_days,
    coalesce(b.prod_pet > 0 AND b.tef = 0, FALSE)             AS flag_oil_without_tef,
    coalesce(b.tef > 0 AND b.prod_pet = 0, FALSE)             AS flag_tef_without_oil,
    coalesce(b.prod_pet < 0 OR b.prod_gas < 0 OR b.prod_agua < 0, FALSE)
                                                              AS flag_negative_volume
FROM base AS b
JOIN bounds AS bo USING (idpozo);
