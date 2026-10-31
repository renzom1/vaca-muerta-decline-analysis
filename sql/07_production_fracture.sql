-- Production joined to the provisional one-row-per-well fracture data.
--
-- * LEFT join on idpozo: every production row is kept, whether or not the well
--   has an Adjunto IV record (has_fracture_record says which). Restricting to
--   wells with a valid lateral is a universe filter, decided in stage 3.
-- * idpozo alone is the key: it identifies a well per producing formation, and
--   on the 2026-10-31 snapshot the fracture formation and sigla never disagree
--   with production for the same idpozo (re-measured in 08_load_diagnostics.sql).
-- * fracture_per_well has one row per idpozo, so the join cannot fan out;
--   src/load.py still checks the row count before and after.
-- * Only completion columns are taken from Adjunto IV, prefixed frac_ where the
--   name would otherwise clash with a production column (sigla, cuenca,
--   areapermisoconcesion, fecha_data, anio, mes are production's).

CREATE OR REPLACE VIEW production_fracture AS
SELECT
    p.*,
    f.idpozo IS NOT NULL                AS has_fracture_record,
    f.id_base_fractura_adjiv            AS frac_id_base_fractura_adjiv,
    f.formacion_productiva_norm         AS frac_formacion_productiva_norm,
    f.longitud_rama_horizontal_m,
    f.cantidad_fracturas,
    f.tipo_terminacion,
    f.arena_bombeada_nacional_tn,
    f.arena_bombeada_importada_tn,
    f.agua_inyectada_m3,
    f.fecha_inicio_fractura,
    f.fecha_fin_fractura,
    f.n_fracture_rows,
    f.has_later_job                     AS frac_has_later_job,
    f.lateral_differs                   AS frac_lateral_differs
FROM production AS p
LEFT JOIN fracture_per_well AS f USING (idpozo);
