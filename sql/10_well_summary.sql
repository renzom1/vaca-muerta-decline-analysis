-- One row per idpozo (all wells in production, no filtering) with the
-- attributes stage 3 needs as evidence: life span and producing months, early
-- volumes and GOR, peak timing, anomalous-month counts, operators, sigla
-- suffix, and the provisional fracture record (rule C) with its timing
-- relative to first production. Evidence only: nothing is decided here.
--
-- Windows of N producing months (3, 6, 12) are a fixed descriptive grid for
-- comparing candidate GOR windows; the chosen window is a decision-5.2
-- parameter, applied later. A window value is NULL when the well has fewer
-- than N producing months, so a short well is never compared on a shorter
-- window than its peers. Volumes in a window are summed over producing months
-- only (tef > 0 AND prod_pet > 0).
--
-- sigla_suffix: the letters in the trailing parentheses of the wellbore name,
-- e.g. 'h' in 'YPF.Nq.AdlA-1001(h)'. By naming practice (h) = horizontal,
-- (d) = directional. Undocumented in the dictionary: corroborating evidence
-- only, never a rule (stage 3 plan, adjustment 4).

CREATE OR REPLACE VIEW well_summary AS
WITH
file_start AS (
    SELECT min(period_month) AS file_first_month FROM production
),
attrs AS (
    -- Stage 2 measured one sigla, formation, area and coordinate pair per
    -- idpozo, so any_value is exact for these columns.
    SELECT
        idpozo,
        any_value(sigla)                     AS sigla,
        any_value(formacion_norm)            AS formacion_norm,
        any_value(areapermisoconcesion_norm) AS areapermisoconcesion_norm,
        any_value(cuenca_norm)               AS cuenca_norm,
        any_value(provincia)                 AS provincia,
        any_value(coordenadax)               AS coordenadax,
        any_value(coordenaday)               AS coordenaday,
        string_agg(DISTINCT sub_tipo_recurso_norm, '|' ORDER BY sub_tipo_recurso_norm)
                                             AS sub_tipo_recurso_values,
        count(*) FILTER (WHERE sub_tipo_recurso IS NULL) AS n_rows_sub_tipo_null
    FROM production
    GROUP BY idpozo
),
life AS (
    SELECT
        idpozo,
        min(period_month)                                   AS first_row_month,
        max(period_month)                                   AS last_row_month,
        count(*)                                            AS n_rows,
        any_value(first_producing_month)                    AS first_producing_month,
        -- First month with any hydrocarbon (oil OR gas) and tef > 0: for gas
        -- wells the oil-based first producing month can come years later (in
        -- the 2026-10-31 snapshot ~150 non-Vaca Muerta gas wells first report
        -- oil in 2026-07, nearly all filed on one day).
        min(period_month) FILTER (WHERE tef > 0 AND (prod_pet > 0 OR prod_gas > 0))
                                                            AS first_hydrocarbon_month,
        any_value(last_producing_month)                     AS last_producing_month,
        count(*) FILTER (WHERE is_producing)                AS n_producing_months,
        count(*) FILTER (WHERE period_month BETWEEN first_producing_month
                                               AND last_producing_month) AS n_rows_in_producing_span,
        sum(prod_pet)                                       AS cum_oil_m3_all_rows,
        -- early volumes over the first N producing months
        sum(prod_pet) FILTER (WHERE producing_month_number <= 3)  AS oil_m3_first3,
        sum(prod_gas) FILTER (WHERE producing_month_number <= 3)  AS gas_thousand_m3_first3,
        sum(prod_pet) FILTER (WHERE producing_month_number <= 6)  AS oil_m3_first6,
        sum(prod_gas) FILTER (WHERE producing_month_number <= 6)  AS gas_thousand_m3_first6,
        sum(prod_pet) FILTER (WHERE producing_month_number <= 12) AS oil_m3_first12,
        sum(prod_gas) FILTER (WHERE producing_month_number <= 12) AS gas_thousand_m3_first12,
        -- peak oil rate (per effective day). Ties on the rate go to the EARLIEST month (code
        -- review F3): the arg_max key is (rate, -producing month number), NULL when the rate is
        -- NULL so those rows are skipped exactly as arg_max(x, rate) skips them.
        max(oil_rate_m3_per_day) FILTER (WHERE is_producing)      AS peak_oil_rate_m3_per_day,
        arg_max(producing_month_number, peak_key) FILTER (WHERE is_producing)
                                                                  AS peak_producing_month_number,
        arg_max(month_on_production, peak_key) FILTER (WHERE is_producing)
                                                                  AS peak_month_on_production,
        max(oil_rate_m3_per_day) FILTER (WHERE producing_month_number <= 12)
                                                                  AS peak12_oil_rate_m3_per_day,
        arg_max(producing_month_number, peak_key) FILTER (WHERE producing_month_number <= 12)
                                                                  AS peak12_producing_month_number,
        -- tef in early life
        min(tef_fraction) FILTER (WHERE producing_month_number <= 12) AS min_tef_fraction_first12,
        median(tef_fraction) FILTER (WHERE producing_month_number <= 12) AS median_tef_fraction_first12,
        -- anomalous-month counts over the whole history
        count(*) FILTER (WHERE flag_tef_zero_inside_life)   AS n_tef_zero_inside_life,
        count(*) FILTER (WHERE flag_tef_above_days)         AS n_tef_above_days,
        count(*) FILTER (WHERE flag_oil_without_tef)        AS n_oil_without_tef,
        count(*) FILTER (WHERE flag_tef_without_oil AND period_month BETWEEN first_producing_month
                                                                     AND last_producing_month)
                                                            AS n_tef_without_oil_inside_life,
        count(*) FILTER (WHERE flag_negative_volume)        AS n_negative_volume,
        -- operators and declared well type
        arg_min(empresa_norm, period_month) FILTER (WHERE is_producing) AS operator_at_first_production,
        arg_max(empresa_norm, period_month)                 AS operator_last,
        count(DISTINCT empresa_norm)                        AS n_operators,
        arg_min(tipopozo_norm, period_month) FILTER (WHERE is_producing) AS tipopozo_at_first_production,
        arg_max(tipopozo_norm, period_month)                AS tipopozo_last
    FROM (SELECT *,
                 CASE WHEN oil_rate_m3_per_day IS NOT NULL
                      THEN {'rate': oil_rate_m3_per_day, 'earlier': -producing_month_number} END AS peak_key
          FROM well_month)
    GROUP BY idpozo
)
SELECT
    a.idpozo,
    a.sigla,
    lower(nullif(regexp_extract(a.sigla, '\(([A-Za-z]+)\)\s*$', 1), '')) AS sigla_suffix,
    a.formacion_norm,
    a.sub_tipo_recurso_values,
    a.n_rows_sub_tipo_null,
    a.areapermisoconcesion_norm,
    a.cuenca_norm,
    a.provincia,
    a.coordenadax,
    a.coordenaday,
    l.first_row_month,
    l.last_row_month,
    l.first_row_month = fs.file_first_month                 AS starts_at_file_start,
    l.n_rows,
    l.first_producing_month,
    year(l.first_producing_month)                           AS first_producing_year,
    l.first_hydrocarbon_month,
    date_diff('month', l.first_hydrocarbon_month, l.first_producing_month)
                                                            AS months_hydrocarbon_before_oil,
    l.last_producing_month,
    l.n_producing_months,
    date_diff('month', l.first_producing_month, l.last_producing_month) + 1
                                                            AS producing_span_months,
    l.n_rows_in_producing_span,
    (date_diff('month', l.first_producing_month, l.last_producing_month) + 1)
        - l.n_rows_in_producing_span                        AS n_missing_months_in_span,
    l.cum_oil_m3_all_rows,
    l.oil_m3_first3,  l.gas_thousand_m3_first3,
    l.oil_m3_first6,  l.gas_thousand_m3_first6,
    l.oil_m3_first12, l.gas_thousand_m3_first12,
    -- GOR in m3/m3 (gas is in thousand m3); NULL if fewer than N producing months
    CASE WHEN l.n_producing_months >= 3  THEN l.gas_thousand_m3_first3  * 1000 / l.oil_m3_first3  END AS gor_first3_m3_per_m3,
    CASE WHEN l.n_producing_months >= 6  THEN l.gas_thousand_m3_first6  * 1000 / l.oil_m3_first6  END AS gor_first6_m3_per_m3,
    CASE WHEN l.n_producing_months >= 12 THEN l.gas_thousand_m3_first12 * 1000 / l.oil_m3_first12 END AS gor_first12_m3_per_m3,
    CASE WHEN l.n_producing_months >= 12 THEN l.oil_m3_first12 END AS oil_m3_first12_complete,
    l.peak_oil_rate_m3_per_day,
    l.peak_producing_month_number,
    l.peak_month_on_production,
    l.peak12_oil_rate_m3_per_day,
    l.peak12_producing_month_number,
    l.min_tef_fraction_first12,
    l.median_tef_fraction_first12,
    l.n_tef_zero_inside_life,
    l.n_tef_above_days,
    l.n_oil_without_tef,
    l.n_tef_without_oil_inside_life,
    l.n_negative_volume,
    l.operator_at_first_production,
    l.operator_last,
    l.n_operators,
    l.tipopozo_at_first_production,
    l.tipopozo_last,
    -- provisional fracture record (rule C, 06_fracture_per_well.sql)
    f.idpozo IS NOT NULL                                    AS has_fracture_record,
    f.longitud_rama_horizontal_m,
    f.cantidad_fracturas,
    f.tipo_terminacion_norm,
    f.subtipo_reservorio_norm                               AS frac_subtipo_reservorio_norm,
    f.formacion_productiva_norm                             AS frac_formacion_productiva_norm,
    f.fecha_inicio_fractura,
    f.fecha_fin_fractura,
    f.n_fracture_rows,
    f.has_later_job,
    f.lateral_differs,
    d.n_exact_duplicate_rows                                AS frac_n_exact_duplicate_rows,
    d.has_end_before_start                                  AS frac_has_end_before_start,
    d.has_date_after_snapshot                               AS frac_has_date_after_snapshot,
    -- months from the (earliest) fracture start to the first producing month:
    -- positive = fractured before first production (expected); negative = the
    -- recorded job came AFTER the well started producing.
    date_diff('month', date_trunc('month', f.fecha_inicio_fractura), l.first_producing_month)
                                                            AS months_frac_start_to_first_production
FROM attrs AS a
JOIN life AS l USING (idpozo)
CROSS JOIN file_start AS fs
LEFT JOIN fracture_per_well AS f USING (idpozo)
LEFT JOIN fracture_well_diagnostics AS d USING (idpozo);
