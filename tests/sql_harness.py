"""Build a small synthetic DuckDB database through the real pipeline SQL (sql/NN_*.sql).

The tests of the SQL rules (tests/test_sql_rules.py) and the stage 6 leakage test use it.
Rows are written to CSV files with the published column names, then loaded exactly as
src/load.py does: analysis_params from config/analysis_params.csv (optionally overridden),
raw tables (00-01), a snapshot_log, then every other SQL file in name order. Nothing
in data/ is read or written.
"""

from __future__ import annotations

import csv
import sys
import tempfile
from datetime import date
from pathlib import Path

import duckdb

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))
import load  # noqa: E402

PRODUCTION_HEADER = [
    "idempresa", "anio", "mes", "idpozo", "prod_pet", "prod_gas", "prod_agua", "iny_agua", "iny_gas", "iny_co2",
    "iny_otro", "tef", "vida_util", "tipoextraccion", "tipoestado", "tipopozo", "observaciones", "fechaingreso",
    "rectificado", "habilitado", "idusuario", "empresa", "sigla", "formprod", "profundidad", "formacion",
    "idareapermisoconcesion", "areapermisoconcesion", "idareayacimiento", "areayacimiento", "cuenca", "provincia",
    "coordenadax", "coordenaday", "tipo_de_recurso", "proyecto", "clasificacion", "subclasificacion",
    "sub_tipo_recurso", "fecha_data"]
FRACTURE_HEADER = [
    "id_base_fractura_adjiv", "idpozo", "sigla", "cuenca", "areapermisoconcesion", "yacimiento",
    "formacion_productiva", "tipo_reservorio", "subtipo_reservorio", "longitud_rama_horizontal_m",
    "cantidad_fracturas", "tipo_terminacion", "arena_bombeada_nacional_tn", "arena_bombeada_importada_tn",
    "agua_inyectada_m3", "co2_inyectado_m3", "presion_maxima_psi", "potencia_equipos_fractura_hp",
    "fecha_inicio_fractura", "fecha_fin_fractura", "fecha_data", "anio_if", "mes_if", "anio_ff", "mes_ff",
    "anio_carga", "mes_carga", "empresa_informante", "mes", "anio"]

SNAPSHOT = date(2026, 10, 31)
T_MONTH = date(2026, 8, 1)   # last_complete_month in config/analysis_params.csv (5.5)


def month_add(d: date, k: int) -> date:
    m = d.year * 12 + d.month - 1 + k
    return date(m // 12, m % 12 + 1, 1)


def days_in(d: date) -> int:
    return (month_add(d, 1) - d).days


def months(first: date, last: date) -> list[date]:
    out, d = [], first
    while d <= last:
        out.append(d)
        d = month_add(d, 1)
    return out


def production_rows(idpozo: int, series: list[tuple], *, area: str = "AREA UNO ", x: float = -68.5,
                    y: float = -38.5, formacion: str = "vaca muerta", sub_tipo: str | None = "SHALE",
                    empresa: str = "OPERADORA S.A.") -> list[dict]:
    """series: (month, prod_pet m3, prod_gas thousand m3, tef days) per reported month."""
    rows = []
    for m, oil, gas, tef in series:
        last_day = month_add(m, 1).toordinal() - 1
        rows.append({
            "idempresa": "OPE", "anio": m.year, "mes": m.month, "idpozo": idpozo, "prod_pet": oil, "prod_gas": gas,
            "prod_agua": 0, "iny_agua": 0, "iny_gas": 0, "iny_co2": 0, "iny_otro": 0, "tef": tef, "vida_util": "",
            "tipoextraccion": "Surgencia Natural", "tipoestado": "Extracción Efectiva", "tipopozo": "Petrolífero",
            "observaciones": "", "fechaingreso": f"{month_add(m, 1).isoformat()} 10:00:00", "rectificado": "f",
            "habilitado": "t", "idusuario": 1, "empresa": empresa, "sigla": f"OPE.Nq.T-{idpozo}(h)", "formprod": "VMUT",
            "profundidad": 3000, "formacion": formacion, "idareapermisoconcesion": "A1",
            "areapermisoconcesion": area, "idareayacimiento": "Y1", "areayacimiento": "YAC", "cuenca": "NEUQUINA",
            "provincia": "Neuquén", "coordenadax": x, "coordenaday": y, "tipo_de_recurso": "NO CONVENCIONAL",
            "proyecto": "", "clasificacion": "EXPLOTACION", "subclasificacion": "DESARROLLO",
            "sub_tipo_recurso": sub_tipo if sub_tipo is not None else "",
            "fecha_data": date.fromordinal(last_day).isoformat()})
    return rows


def fracture_row(job_id: int, idpozo: int, start: date, lateral_m: float = 2500.0) -> dict:
    return {
        "id_base_fractura_adjiv": job_id, "idpozo": idpozo, "sigla": f"OPE.Nq.T-{idpozo}(h)", "cuenca": "NEUQUINA",
        "areapermisoconcesion": "AREA UNO", "yacimiento": "YAC", "formacion_productiva": "vaca muerta",
        "tipo_reservorio": "NO CONVENCIONAL", "subtipo_reservorio": "SHALE", "longitud_rama_horizontal_m": lateral_m,
        "cantidad_fracturas": 30, "tipo_terminacion": "Plug and Perf", "arena_bombeada_nacional_tn": 1000,
        "arena_bombeada_importada_tn": 0, "agua_inyectada_m3": 50000, "co2_inyectado_m3": 0,
        "presion_maxima_psi": 9000, "potencia_equipos_fractura_hp": 20000, "fecha_inicio_fractura": start.isoformat(),
        "fecha_fin_fractura": start.isoformat(), "fecha_data": "2026-10-01 00:00:00", "anio_if": start.year,
        "mes_if": start.month, "anio_ff": start.year, "mes_ff": start.month, "anio_carga": 2026, "mes_carga": 10,
        "empresa_informante": "OPERADORA S.A.", "mes": start.month, "anio": start.year}


def decline_series(first: date, last: date, q0: float = 150.0, d_per_month: float = 0.04,
                   gor_m3_per_m3: float = 150.0, ramp: tuple[float, ...] = (0.6, 0.9)) -> list[tuple]:
    """Full-uptime monthly series: a short ramp-up, then an exponential decline of the daily rate."""
    out = []
    for k, m in enumerate(months(first, last)):
        dim = days_in(m)
        rate = q0 * (ramp[k] if k < len(ramp) else (1 - d_per_month) ** (k - len(ramp)))
        oil = round(rate * dim, 3)
        out.append((m, oil, round(oil * gor_m3_per_m3 / 1000.0, 3), dim))
    return out


def _write_csv(path: Path, header: list[str], rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def build_db(production: list[dict], fracture: list[dict],
             params: dict[tuple[str, str], str] | None = None) -> duckdb.DuckDBPyConnection:
    """In-memory database built by the real sql/ files from the given rows."""
    tmp = Path(tempfile.mkdtemp(prefix="vm_sql_test_"))
    prod_csv, frac_csv = tmp / "production.csv", tmp / "fracture.csv"
    _write_csv(prod_csv, PRODUCTION_HEADER, production)
    _write_csv(frac_csv, FRACTURE_HEADER, fracture)
    con = duckdb.connect()
    con.execute("SET VARIABLE production_csv = ?", [prod_csv.as_posix()])
    con.execute("SET VARIABLE fracture_csv = ?", [frac_csv.as_posix()])
    load.create_params_table(con)
    for (d, n), v in (params or {}).items():
        con.execute("UPDATE analysis_params SET value = ? WHERE decision = ? AND name = ?", [v, d, n])
    sql_files = sorted((REPO_ROOT / "sql").glob("[0-9][0-9]_*.sql"))
    for path in sql_files[:2]:
        con.execute(path.read_text(encoding="utf-8"))
    con.execute("""CREATE TABLE snapshot_log (
        source VARCHAR, file_name VARCHAR, sha256 VARCHAR, size_bytes BIGINT, source_last_modified VARCHAR,
        downloaded_at VARCHAR, snapshot_date DATE, manifest_row_count BIGINT, loaded_row_count BIGINT,
        loaded_at_utc TIMESTAMP, duckdb_version VARCHAR)""")
    for source, table in (("production", "raw_production"), ("fracture", "raw_fracture")):
        n = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        con.execute("INSERT INTO snapshot_log VALUES (?, 'synthetic', '', 0, '2026-10-22', '2026-10-31T12:00:00-03:00', "
                    "?, ?, ?, TIMESTAMP '2026-10-31 15:00:00', ?)", [source, SNAPSHOT, n, n, duckdb.__version__])
    for path in sql_files[2:]:
        con.execute(path.read_text(encoding="utf-8"))
    return con
