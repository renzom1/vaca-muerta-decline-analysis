-- Typed Adjunto IV at job level: one row per raw row (one row per reported
-- fracture job; an idpozo can have several), source names and order kept.
--
-- Adjunto IV has no published dictionary. Meanings measured on the 2026-10-31
-- snapshot (re-measured each load in 08_load_diagnostics.sql):
-- * anio / mes equal anio_if / mes_if: the month the fracture STARTED;
-- * anio_ff / mes_ff: the month it ended;
-- * fecha_data is a LOAD timestamp (anio_carga / mes_carga are its month).
--   Production's column of the same name is the reported period's last day.
-- Units as in the column names: lateral in m, sand in tonnes, water and CO2 in
-- m3, pressure in psi, power in hp.

CREATE OR REPLACE VIEW fracture_job AS
SELECT
    * REPLACE (
        strict_int(id_base_fractura_adjiv)          AS id_base_fractura_adjiv,
        strict_int(idpozo)                          AS idpozo,
        strict_double(longitud_rama_horizontal_m)   AS longitud_rama_horizontal_m,
        strict_int(cantidad_fracturas)              AS cantidad_fracturas,
        strict_double(arena_bombeada_nacional_tn)   AS arena_bombeada_nacional_tn,
        strict_double(arena_bombeada_importada_tn)  AS arena_bombeada_importada_tn,
        strict_double(agua_inyectada_m3)            AS agua_inyectada_m3,
        strict_double(co2_inyectado_m3)             AS co2_inyectado_m3,
        strict_double(presion_maxima_psi)           AS presion_maxima_psi,
        strict_double(potencia_equipos_fractura_hp) AS potencia_equipos_fractura_hp,
        strict_date(fecha_inicio_fractura)          AS fecha_inicio_fractura,
        strict_date(fecha_fin_fractura)             AS fecha_fin_fractura,
        strict_timestamp(fecha_data)                AS fecha_data,
        strict_int(anio_if)                         AS anio_if,
        strict_int(mes_if)                          AS mes_if,
        strict_int(anio_ff)                         AS anio_ff,
        strict_int(mes_ff)                          AS mes_ff,
        strict_int(anio_carga)                      AS anio_carga,
        strict_int(mes_carga)                       AS mes_carga,
        strict_int(mes)                             AS mes,
        strict_int(anio)                            AS anio
    ),
    norm_text(formacion_productiva) AS formacion_productiva_norm,
    norm_text(tipo_reservorio)      AS tipo_reservorio_norm,
    norm_text(subtipo_reservorio)   AS subtipo_reservorio_norm,
    norm_text(areapermisoconcesion) AS areapermisoconcesion_norm,
    norm_text(yacimiento)           AS yacimiento_norm,
    norm_text(tipo_terminacion)     AS tipo_terminacion_norm,
    norm_text(cuenca)               AS cuenca_norm
FROM raw_fracture;
