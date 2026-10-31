-- Typed production: one row per raw row (no filtering), source column names
-- and order kept as published, values cast with the strict macros (00).
--
-- Units (dataset dictionary): prod_pet, prod_agua, iny_agua, iny_otro in m3;
-- prod_gas, iny_gas, iny_co2 in THOUSAND m3; tef in days (effective production
-- days in the month); coordenadax = longitude, coordenaday = latitude in WGS84
-- decimal degrees (the dictionary labels them the other way round; see the
-- Known pitfalls in CLAUDE.md).
--
-- Added columns (suffixes, never replacing a source column):
-- * period_month: first day of the reported month, for date arithmetic.
-- * *_norm: trimmed, lowercased text for filtering. Needed because values are
--   lowercase in some columns ('vaca muerta') and have trailing spaces in
--   others (areapermisoconcesion).

CREATE OR REPLACE VIEW production AS
SELECT
    * REPLACE (
        strict_int(anio)              AS anio,
        strict_int(mes)               AS mes,
        strict_int(idpozo)            AS idpozo,
        strict_double(prod_pet)       AS prod_pet,
        strict_double(prod_gas)       AS prod_gas,
        strict_double(prod_agua)      AS prod_agua,
        strict_double(iny_agua)       AS iny_agua,
        strict_double(iny_gas)        AS iny_gas,
        strict_double(iny_co2)        AS iny_co2,
        strict_double(iny_otro)       AS iny_otro,
        strict_double(tef)            AS tef,
        strict_double(vida_util)      AS vida_util,
        strict_timestamp(fechaingreso) AS fechaingreso,
        strict_bool(rectificado)      AS rectificado,
        strict_bool(habilitado)       AS habilitado,
        strict_int(idusuario)         AS idusuario,
        strict_double(profundidad)    AS profundidad,
        strict_double(coordenadax)    AS coordenadax,
        strict_double(coordenaday)    AS coordenaday,
        strict_date(fecha_data)       AS fecha_data
    ),
    -- try_ variant: a NULL or out-of-range anio/mes gives NULL, not an error.
    try(make_date(strict_int(anio), strict_int(mes), 1)) AS period_month,
    norm_text(formacion)              AS formacion_norm,
    norm_text(sub_tipo_recurso)       AS sub_tipo_recurso_norm,
    norm_text(areapermisoconcesion)   AS areapermisoconcesion_norm,
    norm_text(areayacimiento)         AS areayacimiento_norm,
    norm_text(empresa)                AS empresa_norm,
    norm_text(tipopozo)               AS tipopozo_norm,
    norm_text(tipoestado)             AS tipoestado_norm,
    norm_text(tipoextraccion)         AS tipoextraccion_norm,
    norm_text(cuenca)                 AS cuenca_norm
FROM raw_production;
