-- Lateral-unverified flag (decision 5.19): a lateral that production contradicts.
-- A well is flagged when BOTH hold:
--   1 its oil over the first N producing months of usable history, per 1,000 m
--     of lateral, is more than K robust standard deviations above the median of
--     the fit universe, on the log scale (robust SD = 1.4826 x MAD, the normal-
--     consistent scale of the median absolute deviation);
--   2 its lateral is below a fraction of the median lateral of its pad: the
--     other Vaca Muerta wells whose wellheads lie within a radius and whose
--     rule C lateral is valid (5.1, >= lateral_min_m).
-- Model-free on purpose: it uses observed oil, never a fit or an EUR.
--
-- One row per idpozo passing funnel steps 1-4 (formation, SHALE, start, lateral),
-- so every GOR variant of the universe (well_universe_for) is covered. The
-- reference median and MAD always come from the approved fit universe.
-- Used only after the fit (stage 5): the flag never changes the universe, the
-- usable history or a fit; well_universe is left untouched.
-- Distances: equirectangular approximation on WGS84 degrees (111,320 m per
-- degree of latitude), accurate to well under 1% at pad scale.

CREATE OR REPLACE TABLE well_lateral_flag AS
WITH
params AS (
    SELECT
        param_num('5.19', 'lateral_flag_robust_sd')                                  AS k_sd,
        param_num('5.19', 'lateral_flag_pad_fraction')                               AS pad_fraction,
        param_num('5.19', 'lateral_flag_pad_radius_m')                               AS radius_m,
        CAST(param_num('5.19', 'lateral_flag_oil_window_producing_months') AS INTEGER) AS n_months,
        param_text('1', 'formation_norm')                                            AS formation_norm,
        param_num('5.1', 'lateral_min_m')                                            AS lateral_min_m
),
cand AS (
    SELECT u.idpozo, u.in_fit_universe, u.longitud_rama_horizontal_m, s.coordenadax, s.coordenaday
    FROM well_universe AS u
    JOIN well_summary AS s USING (idpozo)
    WHERE u.pass_formation AND u.pass_shale AND u.pass_start AND u.pass_lateral
),
oil AS (
    SELECT m.idpozo, sum(m.prod_pet) AS oil_m3, count(*) AS n_months_found
    FROM well_month_fit AS m CROSS JOIN params AS p
    WHERE m.in_usable_history AND m.is_producing AND m.producing_month_number <= p.n_months
    GROUP BY m.idpozo
),
x AS (
    SELECT c.*, o.oil_m3 AS oil_first_window_m3,
           o.oil_m3 / (c.longitud_rama_horizontal_m / 1000.0) AS oil_first_window_per_1000m_m3,
           CASE WHEN o.n_months_found >= p.n_months AND o.oil_m3 > 0
                THEN ln(o.oil_m3 / (c.longitud_rama_horizontal_m / 1000.0)) END AS ln_oil_per_1000m
    FROM cand AS c CROSS JOIN params AS p
    LEFT JOIN oil AS o USING (idpozo)
),
ref AS (
    SELECT median(ln_oil_per_1000m) AS med FROM x WHERE in_fit_universe
),
ref_sd AS (
    SELECT r.med, 1.4826 * median(abs(x.ln_oil_per_1000m - r.med)) AS robust_sd
    FROM x CROSS JOIN ref AS r
    WHERE x.in_fit_universe
    GROUP BY r.med
),
pad AS (
    SELECT c.idpozo,
           median(n.longitud_rama_horizontal_m) AS pad_median_lateral_m,
           count(*)                             AS pad_wells_valid_lateral
    FROM cand AS c
    CROSS JOIN params AS p
    JOIN well_summary AS n
      ON n.idpozo <> c.idpozo
     AND n.formacion_norm = p.formation_norm
     AND n.has_fracture_record
     AND n.longitud_rama_horizontal_m >= p.lateral_min_m
     AND sqrt(power((n.coordenadax - c.coordenadax) * 111320 * cos(radians(c.coordenaday)), 2)
              + power((n.coordenaday - c.coordenaday) * 111320, 2)) <= p.radius_m
    GROUP BY c.idpozo
)
SELECT
    x.idpozo,
    x.in_fit_universe,
    x.longitud_rama_horizontal_m,
    x.oil_first_window_m3,
    x.oil_first_window_per_1000m_m3,
    (x.ln_oil_per_1000m - s.med) / s.robust_sd                       AS robust_z_log_oil_per_1000m,
    pd.pad_median_lateral_m,
    coalesce(pd.pad_wells_valid_lateral, 0)                          AS pad_wells_valid_lateral,
    x.longitud_rama_horizontal_m / pd.pad_median_lateral_m           AS lateral_over_pad_median,
    coalesce((x.ln_oil_per_1000m - s.med) / s.robust_sd > p.k_sd
             AND x.longitud_rama_horizontal_m < p.pad_fraction * pd.pad_median_lateral_m,
             FALSE)                                                  AS flag_lateral_unverified
FROM x
CROSS JOIN ref_sd AS s
CROSS JOIN params AS p
LEFT JOIN pad AS pd USING (idpozo);
