-- Load diagnostics: grain, join and data-quality MEASUREMENTS for the loaded
-- snapshot. Nothing here filters or fixes data; every rule that acts on these
-- numbers is a stage 3 decision (decision 5.x).
--
-- One row per metric: section, metric, value (numeric, NULL when the result is
-- text), detail (criterion or text result). The snapshot hashes are repeated on
-- every row so the exported CSV (reports/stage2_load_diagnostics.csv) is
-- self-describing. Materialized as a table so stage 3 and findings.md can cite
-- exact numbers.

CREATE OR REPLACE TABLE load_diagnostics AS
WITH
p AS (SELECT * FROM production),
f AS (SELECT * FROM fracture_job),
snap AS (
    SELECT
        max(sha256) FILTER (WHERE source = 'production') AS production_sha256,
        max(sha256) FILTER (WHERE source = 'fracture')   AS fracture_sha256,
        max(snapshot_date) FILTER (WHERE source = 'fracture') AS fracture_snapshot_date
    FROM snapshot_log
),
-- Swapped coordinates. Argentina spans longitudes about -73.6 to -53.6 and
-- latitudes about -21.8 to -55.1, so a value above -50 can only be a latitude
-- and, paired with it, a value below -50 can only be a longitude.
swapped AS (
    SELECT *
    FROM p
    WHERE coordenadax > -50 AND coordenaday < -50
),
prod_wells AS (SELECT DISTINCT idpozo, formacion_norm FROM p),
frac_wells AS (SELECT DISTINCT idpozo, formacion_productiva_norm FROM f),
metrics AS (
    -- ---------------------------------------------------------------- production grain
    SELECT 'production grain' AS section, 'rows' AS metric, count(*)::DOUBLE AS value, NULL AS detail FROM p
    UNION ALL SELECT 'production grain', 'period min .. max (anio, mes)', NULL,
        strftime(min(period_month), '%Y-%m') || ' .. ' || strftime(max(period_month), '%Y-%m') FROM p
    UNION ALL SELECT 'production grain', 'duplicated (idpozo, anio, mes) keys', count(*), 'keys with more than one row'
        FROM (SELECT idpozo, anio, mes FROM p GROUP BY ALL HAVING count(*) > 1)
    UNION ALL SELECT 'production grain', 'distinct idpozo', count(DISTINCT idpozo), 'idpozo = well per producing formation' FROM p
    UNION ALL SELECT 'production grain', 'distinct sigla', count(DISTINCT sigla), 'sigla = wellbore' FROM p
    UNION ALL SELECT 'production grain', 'sigla with more than one idpozo', count(*), 'wellbores reported in several formations'
        FROM (SELECT sigla FROM p GROUP BY sigla HAVING count(DISTINCT idpozo) > 1)
    UNION ALL SELECT 'production grain', 'idpozo with more than one sigla', count(*), NULL
        FROM (SELECT idpozo FROM p GROUP BY idpozo HAVING count(DISTINCT sigla) > 1)
    UNION ALL SELECT 'production grain', 'idpozo with more than one formacion_norm', count(*), NULL
        FROM (SELECT idpozo FROM p GROUP BY idpozo HAVING count(DISTINCT formacion_norm) > 1)
    UNION ALL SELECT 'production grain', 'idpozo with more than one areapermisoconcesion_norm', count(*), NULL
        FROM (SELECT idpozo FROM p GROUP BY idpozo HAVING count(DISTINCT areapermisoconcesion_norm) > 1)
    UNION ALL SELECT 'production grain', 'idpozo with more than one empresa_norm', count(*), 'operator changed during the well''s history'
        FROM (SELECT idpozo FROM p GROUP BY idpozo HAVING count(DISTINCT empresa_norm) > 1)
    UNION ALL SELECT 'production grain', 'fecha_data not equal to last day of (anio, mes)', count(*), NULL
        FROM p WHERE fecha_data IS DISTINCT FROM last_day(period_month)

    -- ---------------------------------------------------------------- production values
    UNION ALL SELECT 'production values', 'tef NULL', count(*), NULL FROM p WHERE tef IS NULL
    UNION ALL SELECT 'production values', 'tef = 0', count(*), NULL FROM p WHERE tef = 0
    UNION ALL SELECT 'production values', 'tef > days in month', count(*), 'tef > day(last_day(period_month))'
        FROM p WHERE tef > day(last_day(period_month))
    UNION ALL SELECT 'production values', 'tef max', max(tef), 'days' FROM p
    UNION ALL SELECT 'production values', 'prod_pet NULL', count(*), NULL FROM p WHERE prod_pet IS NULL
    UNION ALL SELECT 'production values', 'prod_pet < 0', count(*), NULL FROM p WHERE prod_pet < 0
    UNION ALL SELECT 'production values', 'prod_gas NULL', count(*), NULL FROM p WHERE prod_gas IS NULL
    UNION ALL SELECT 'production values', 'prod_gas < 0', count(*), NULL FROM p WHERE prod_gas < 0
    UNION ALL SELECT 'production values', 'prod_agua NULL', count(*), NULL FROM p WHERE prod_agua IS NULL
    UNION ALL SELECT 'production values', 'prod_agua < 0', count(*), NULL FROM p WHERE prod_agua < 0
    UNION ALL SELECT 'production values', 'non-finite prod_pet/prod_gas/prod_agua/tef', count(*), 'inf or nan'
        FROM p WHERE isinf(prod_pet) OR isnan(prod_pet) OR isinf(prod_gas) OR isnan(prod_gas)
                  OR isinf(prod_agua) OR isnan(prod_agua) OR isinf(tef) OR isnan(tef)
    UNION ALL SELECT 'production values', 'sub_tipo_recurso NULL', count(*), NULL FROM p WHERE sub_tipo_recurso IS NULL
    UNION ALL SELECT 'production values', 'sub_tipo_recurso NULL, formacion_norm = vaca muerta', count(*), NULL
        FROM p WHERE sub_tipo_recurso IS NULL AND formacion_norm = 'vaca muerta'
    UNION ALL SELECT 'production values', 'sub_tipo_recurso NULL, distinct idpozo (vaca muerta)', count(DISTINCT idpozo), NULL
        FROM p WHERE sub_tipo_recurso IS NULL AND formacion_norm = 'vaca muerta'

    -- ---------------------------------------------------------------- coordinates
    UNION ALL SELECT 'coordinates', 'rows with x and y apparently swapped', count(*),
        'criterion: coordenadax > -50 AND coordenaday < -50 (Argentina: longitude -73.6..-53.6, latitude -21.8..-55.1)'
        FROM swapped
    UNION ALL SELECT 'coordinates', 'idpozo with swapped rows', count(DISTINCT idpozo), NULL FROM swapped
    UNION ALL SELECT 'coordinates', 'swapped wells: idpozo / formacion / area / rows of total', NULL,
        (SELECT string_agg(
                    'idpozo=' || s.idpozo || ' formacion=' || s.formacion || ' area=' || trim(s.areapermisoconcesion)
                    || ' swapped_rows=' || s.n || ' of ' || t.n_total,
                    '; ' ORDER BY s.idpozo)
         FROM (SELECT idpozo, formacion, areapermisoconcesion, count(*) AS n FROM swapped GROUP BY ALL) AS s
         JOIN (SELECT idpozo, count(*) AS n_total FROM p GROUP BY idpozo) AS t USING (idpozo))
    UNION ALL SELECT 'coordinates', 'rows outside Argentina and not swapped', count(*),
        'NOT (coordenadax BETWEEN -74 AND -53 AND coordenaday BETWEEN -56 AND -21), excluding swapped rows'
        FROM p WHERE NOT (coordenadax BETWEEN -74 AND -53 AND coordenaday BETWEEN -56 AND -21)
                 AND NOT (coordenadax > -50 AND coordenaday < -50)
    UNION ALL SELECT 'coordinates', 'idpozo with more than one coordinate pair', count(*), NULL
        FROM (SELECT idpozo FROM p GROUP BY idpozo HAVING count(DISTINCT (coordenadax, coordenaday)) > 1)

    -- ---------------------------------------------------------------- text normalization
    UNION ALL SELECT 'text normalization', 'distinct areapermisoconcesion (raw)', count(DISTINCT areapermisoconcesion), 'production' FROM p
    UNION ALL SELECT 'text normalization', 'distinct areapermisoconcesion_norm', count(DISTINCT areapermisoconcesion_norm), 'production, trim + lower' FROM p
    UNION ALL SELECT 'text normalization', 'distinct strip_accents(areapermisoconcesion_norm)', count(DISTINCT strip_accents(areapermisoconcesion_norm)), 'production' FROM p
    UNION ALL SELECT 'text normalization', 'distinct empresa (raw)', count(DISTINCT empresa), 'production' FROM p
    UNION ALL SELECT 'text normalization', 'distinct empresa_norm', count(DISTINCT empresa_norm), 'production, trim + lower' FROM p
    UNION ALL SELECT 'text normalization', 'distinct strip_accents(empresa_norm)', count(DISTINCT strip_accents(empresa_norm)), 'production' FROM p
    UNION ALL SELECT 'text normalization', 'distinct areapermisoconcesion_norm (fracture)', count(DISTINCT areapermisoconcesion_norm), 'fracture, trim + lower' FROM f
    UNION ALL SELECT 'text normalization', 'distinct strip_accents(areapermisoconcesion_norm) (fracture)', count(DISTINCT strip_accents(areapermisoconcesion_norm)), 'fracture' FROM f
    UNION ALL SELECT 'text normalization', 'rows with leading/trailing spaces in areapermisoconcesion', count(*), 'production'
        FROM p WHERE areapermisoconcesion <> trim(areapermisoconcesion)

    -- ---------------------------------------------------------------- fracture jobs
    UNION ALL SELECT 'fracture jobs', 'rows', count(*), NULL FROM f
    UNION ALL SELECT 'fracture jobs', 'distinct idpozo', count(DISTINCT idpozo), NULL FROM f
    UNION ALL SELECT 'fracture jobs', 'idpozo with more than one row', count(*), NULL FROM fracture_well_diagnostics WHERE n_rows > 1
    UNION ALL SELECT 'fracture jobs', 'idpozo with more than one row (vaca muerta)', count(*), NULL
        FROM fracture_well_diagnostics AS d
        WHERE n_rows > 1 AND idpozo IN (SELECT idpozo FROM f WHERE formacion_productiva_norm = 'vaca muerta')
    UNION ALL SELECT 'fracture jobs', 'exact duplicate rows (extra copies)', sum(n_exact_duplicate_rows),
        'same idpozo, lateral, stages, start, end, water' FROM fracture_well_diagnostics
    UNION ALL SELECT 'fracture jobs', 'idpozo with more than one formacion_productiva', count(*), NULL
        FROM fracture_well_diagnostics WHERE n_formations > 1
    UNION ALL SELECT 'fracture jobs', 'rows with lateral = 0', count(*), NULL FROM f WHERE longitud_rama_horizontal_m = 0
    UNION ALL SELECT 'fracture jobs', 'rows with lateral = 0 (vaca muerta)', count(*), NULL
        FROM f WHERE longitud_rama_horizontal_m = 0 AND formacion_productiva_norm = 'vaca muerta'
    UNION ALL SELECT 'fracture jobs', 'rows with lateral NULL', count(*), NULL FROM f WHERE longitud_rama_horizontal_m IS NULL
    UNION ALL SELECT 'fracture jobs', 'rows with fecha_fin_fractura < fecha_inicio_fractura', count(*), NULL
        FROM f WHERE fecha_fin_fractura < fecha_inicio_fractura
    UNION ALL SELECT 'fracture jobs', 'rows with a fracture date after the snapshot', count(*),
        'fecha_inicio_fractura or fecha_fin_fractura > fracture download date ' || any_value(s.fracture_snapshot_date)
        FROM f CROSS JOIN snap AS s
        WHERE f.fecha_inicio_fractura > s.fracture_snapshot_date OR f.fecha_fin_fractura > s.fracture_snapshot_date
    UNION ALL SELECT 'fracture jobs', 'fracture start min .. max', NULL,
        min(fecha_inicio_fractura) || ' .. ' || max(fecha_inicio_fractura) FROM f
    -- Inferred meanings of undocumented columns (see 03_fracture_job_typed.sql)
    UNION ALL SELECT 'fracture jobs', 'rows where (anio, mes) differs from (anio_if, mes_if)', count(*),
        'checks the inferred meaning: anio/mes = fracture start month'
        FROM f WHERE anio IS DISTINCT FROM anio_if OR mes IS DISTINCT FROM mes_if
    UNION ALL SELECT 'fracture jobs', 'rows where (anio_if, mes_if) differs from fecha_inicio_fractura', count(*), NULL
        FROM f WHERE anio_if IS DISTINCT FROM year(fecha_inicio_fractura) OR mes_if IS DISTINCT FROM month(fecha_inicio_fractura)
    UNION ALL SELECT 'fracture jobs', 'rows where (anio_ff, mes_ff) differs from fecha_fin_fractura', count(*), NULL
        FROM f WHERE anio_ff IS DISTINCT FROM year(fecha_fin_fractura) OR mes_ff IS DISTINCT FROM month(fecha_fin_fractura)
    UNION ALL SELECT 'fracture jobs', 'rows where (anio_carga, mes_carga) differs from fecha_data', count(*),
        'checks the inferred meaning: fecha_data = load timestamp'
        FROM f WHERE anio_carga IS DISTINCT FROM year(fecha_data) OR mes_carga IS DISTINCT FROM month(fecha_data)

    -- ---------------------------------------------------------------- fracture per well (provisional rule C)
    UNION ALL SELECT 'fracture per well', 'wells', count(*), 'provisional rule C: earliest job wins' FROM fracture_per_well
    UNION ALL SELECT 'fracture per well', 'wells with has_later_job', count(*),
        'another job starts > ' || param_text('5.1', 'later_job_gap_days') || ' days after the first'
        FROM fracture_per_well WHERE has_later_job
    UNION ALL SELECT 'fracture per well', 'wells with lateral_differs', count(*), 'rows report more than one distinct lateral'
        FROM fracture_per_well WHERE lateral_differs
    UNION ALL SELECT 'fracture per well', 'vaca muerta wells with lateral = 0 (after rule C)', count(*), NULL
        FROM fracture_per_well WHERE formacion_productiva_norm = 'vaca muerta' AND longitud_rama_horizontal_m = 0

    -- ---------------------------------------------------------------- production vs Adjunto IV
    UNION ALL SELECT 'production vs fracture', 'idpozo in production, not in Adjunto IV', count(*), NULL
        FROM (SELECT idpozo FROM prod_wells EXCEPT SELECT idpozo FROM frac_wells)
    UNION ALL SELECT 'production vs fracture', 'idpozo in Adjunto IV, not in production', count(*), 'production file is unconventional only'
        FROM (SELECT idpozo FROM frac_wells EXCEPT SELECT idpozo FROM prod_wells)
    UNION ALL SELECT 'production vs fracture', 'vaca muerta idpozo in production', count(*), 'formacion_norm = vaca muerta (any sub_tipo_recurso)'
        FROM prod_wells WHERE formacion_norm = 'vaca muerta'
    UNION ALL SELECT 'production vs fracture', 'vaca muerta idpozo in production, not in Adjunto IV', count(*), NULL
        FROM (SELECT idpozo FROM prod_wells WHERE formacion_norm = 'vaca muerta' EXCEPT SELECT idpozo FROM frac_wells)
    UNION ALL SELECT 'production vs fracture', 'vaca muerta idpozo in Adjunto IV, not in production', count(*), NULL
        FROM (SELECT idpozo FROM frac_wells WHERE formacion_productiva_norm = 'vaca muerta' EXCEPT SELECT idpozo FROM prod_wells)
    UNION ALL SELECT 'production vs fracture', 'same idpozo, different formation', count(*), 'formacion_norm vs formacion_productiva_norm'
        FROM (SELECT DISTINCT pw.idpozo FROM prod_wells AS pw JOIN frac_wells AS fw USING (idpozo)
              WHERE pw.formacion_norm IS DISTINCT FROM fw.formacion_productiva_norm)
    UNION ALL SELECT 'production vs fracture', 'same idpozo, different sigla', count(*), NULL
        FROM (SELECT DISTINCT ps.idpozo FROM (SELECT DISTINCT idpozo, sigla FROM p) AS ps
              JOIN (SELECT DISTINCT idpozo, sigla FROM f) AS fs USING (idpozo)
              WHERE ps.sigla IS DISTINCT FROM fs.sigla)

    -- ---------------------------------------------------------------- join production_fracture
    UNION ALL SELECT 'join', 'production rows with a fracture record', count(*), NULL
        FROM production_fracture WHERE has_fracture_record
    UNION ALL SELECT 'join', 'production rows without a fracture record', count(*), NULL
        FROM production_fracture WHERE NOT has_fracture_record
    UNION ALL SELECT 'join', 'production idpozo with a fracture record', count(DISTINCT idpozo), NULL
        FROM production_fracture WHERE has_fracture_record
    UNION ALL SELECT 'join', 'production idpozo without a fracture record', count(DISTINCT idpozo), NULL
        FROM production_fracture WHERE NOT has_fracture_record

    -- ---------------------------------------------------------------- casts
    UNION ALL SELECT 'casts', 'total cast failures', sum(n_cast_failures), 'per column in table cast_failures' FROM cast_failures
    UNION ALL SELECT 'casts', 'columns with cast failures', count(*), NULL FROM cast_failures WHERE n_cast_failures > 0
)
-- UNION ALL does not guarantee output order, so sort explicitly: sections in
-- the order above, metrics alphabetically within a section.
SELECT
    m.section,
    m.metric,
    m.value,
    m.detail,
    s.production_sha256,
    s.fracture_sha256
FROM metrics AS m
CROSS JOIN (SELECT production_sha256, fracture_sha256 FROM snap) AS s
ORDER BY
    list_position(['production grain', 'production values', 'coordinates', 'text normalization',
                   'fracture jobs', 'fracture per well', 'production vs fracture', 'join', 'casts'],
                  m.section),
    m.metric;
