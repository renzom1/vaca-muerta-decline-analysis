"""Stage 2 (load): build data/processed/vaca_muerta.duckdb from a manifest snapshot.

Run from the repository root:

    .venv\\Scripts\\python src\\load.py [--snapshot YYYY-MM-DD]

Steps:

1. pick the manifest row of each source (latest by downloaded_at, or the one
   downloaded on --snapshot) and re-verify the file's size and SHA-256;
2. stream each CSV once with Python's csv module to get the header, the row
   count and, for production, exact Decimal sums of prod_pet / prod_gas /
   prod_agua (independent of DuckDB's parser);
3. build the database in a temporary file by running sql/*.sql in name order
   (raw tables, typed views, diagnostics);
4. check control totals and fail loudly on any mismatch;
5. only then replace vaca_muerta.duckdb and write reports/stage2_load_diagnostics.csv.

Nothing in data/raw/ is ever modified. The DuckDB file is derived and is
rebuilt from scratch on every run, so the run is idempotent.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import math
import os
import sys
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import duckdb

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = REPO_ROOT / "data" / "raw"
MANIFEST_PATH = REPO_ROOT / "data" / "manifest.csv"
SQL_DIR = REPO_ROOT / "sql"
PARAMS_PATH = REPO_ROOT / "config" / "analysis_params.csv"
PARAMS_COLUMNS = ["decision", "name", "value", "unit", "status", "description"]
DB_PATH = REPO_ROOT / "data" / "processed" / "vaca_muerta.duckdb"
DIAGNOSTICS_CSV = REPO_ROOT / "reports" / "stage2_load_diagnostics.csv"

# Manifest source name -> DuckDB variable holding the file path (used by 01_raw_tables.sql)
SOURCES = {"production": "production_csv", "fracture": "fracture_csv"}
RAW_TABLES = {"production": "raw_production", "fracture": "raw_fracture"}
TYPED_VIEWS = {"production": "production", "fracture": "fracture_job"}
VOLUME_COLUMNS = ("prod_pet", "prod_gas", "prod_agua")
SUM_REL_TOLERANCE = 1e-9
CHUNK_BYTES = 1024 * 1024

csv.field_size_limit(16 * 1024 * 1024)


class CheckFailed(Exception):
    """A control total or verification did not match."""


@dataclass
class Snapshot:
    source: str
    file_path: Path
    manifest: dict
    header: list[str]
    py_row_count: int
    py_sums: dict[str, Decimal]
    py_unparseable: dict[str, int]

    @property
    def snapshot_date(self) -> date:
        return datetime.fromisoformat(self.manifest["downloaded_at"]).date()


# --------------------------------------------------------------------------- snapshot


def select_manifest_rows(snapshot: str | None) -> dict[str, dict]:
    with open(MANIFEST_PATH, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    selected = {}
    for source in SOURCES:
        candidates = [r for r in rows if r["source"] == source]
        if snapshot:
            candidates = [r for r in candidates if r["downloaded_at"][:10] == snapshot]
        if not candidates:
            raise CheckFailed(f"No manifest row for source '{source}'"
                              + (f" downloaded on {snapshot}" if snapshot else ""))
        # Latest download wins (several rows on the same day only with ingest --force).
        selected[source] = max(candidates, key=lambda r: datetime.fromisoformat(r["downloaded_at"]))
    return selected


def verify_file(row: dict) -> Path:
    path = RAW_DIR / row["file_name"]
    if not path.is_file():
        raise CheckFailed(f"{path} listed in the manifest does not exist")
    size = path.stat().st_size
    if size != int(row["size_bytes"]):
        raise CheckFailed(f"{path.name}: size {size} != manifest {row['size_bytes']}")
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK_BYTES):
            sha.update(chunk)
    if sha.hexdigest() != row["sha256"]:
        raise CheckFailed(f"{path.name}: SHA-256 {sha.hexdigest()} != manifest {row['sha256']}")
    return path


def scan_csv(path: Path, sum_columns: tuple[str, ...]) -> tuple[list[str], int, dict, dict]:
    """Header, row count and exact Decimal sums, with Python's csv module only."""
    sums = {c: Decimal(0) for c in sum_columns}
    unparseable = {c: 0 for c in sum_columns}
    n = 0
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        idx = {c: header.index(c) for c in sum_columns}
        for record in reader:
            n += 1
            for c, i in idx.items():
                value = record[i].strip()
                if value == "":
                    continue
                try:
                    sums[c] += Decimal(value)
                except InvalidOperation:
                    unparseable[c] += 1
    return header, n, sums, unparseable


def prepare_snapshots(snapshot: str | None) -> dict[str, Snapshot]:
    rows = select_manifest_rows(snapshot)
    snapshots = {}
    for source, row in rows.items():
        path = verify_file(row)
        print(f"  {source:10s} {row['file_name']}  sha256 {row['sha256'][:16]}... verified "
              f"({int(row['size_bytes']):,} bytes)")
        sum_cols = VOLUME_COLUMNS if source == "production" else ()
        header, n, sums, unparseable = scan_csv(path, sum_cols)
        snapshots[source] = Snapshot(source, path, row, header, n, sums, unparseable)
    return snapshots


# --------------------------------------------------------------------------- build


def run_sql_files(con: duckdb.DuckDBPyConnection, names: list[Path]) -> None:
    for path in names:
        con.execute(path.read_text(encoding="utf-8"))
        print(f"  ran {path.parent.name}/{path.name}")


def scalar(con: duckdb.DuckDBPyConnection, sql: str):
    return con.execute(sql).fetchone()[0]


def create_snapshot_log(con: duckdb.DuckDBPyConnection, snapshots: dict[str, Snapshot]) -> None:
    con.execute("""
        CREATE OR REPLACE TABLE snapshot_log (
            source VARCHAR, file_name VARCHAR, sha256 VARCHAR, size_bytes BIGINT,
            source_last_modified VARCHAR, downloaded_at VARCHAR, snapshot_date DATE,
            manifest_row_count BIGINT, loaded_row_count BIGINT,
            loaded_at TIMESTAMPTZ, duckdb_version VARCHAR)""")
    loaded_at = datetime.now().astimezone()
    for s in snapshots.values():
        m = s.manifest
        con.execute(
            "INSERT INTO snapshot_log VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [s.source, m["file_name"], m["sha256"], int(m["size_bytes"]), m["source_last_modified"],
             m["downloaded_at"], s.snapshot_date, int(m["row_count"]),
             scalar(con, f"SELECT count(*) FROM {RAW_TABLES[s.source]}"), loaded_at, duckdb.__version__])


def create_params_table(con: duckdb.DuckDBPyConnection) -> int:
    """Load config/analysis_params.csv: the single home of every rule threshold."""
    with open(PARAMS_PATH, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != PARAMS_COLUMNS:
            raise CheckFailed(f"{PARAMS_PATH.name} columns {reader.fieldnames} != {PARAMS_COLUMNS}")
        rows = list(reader)
    keys = [(r["decision"].strip(), r["name"].strip()) for r in rows]
    duplicated = sorted({k for k in keys if keys.count(k) > 1})
    if duplicated:
        raise CheckFailed(f"{PARAMS_PATH.name}: duplicated (decision, name): {duplicated}")
    empty = [k for k, r in zip(keys, rows) if not r["value"].strip()]
    if empty:
        raise CheckFailed(f"{PARAMS_PATH.name}: empty value for {empty}")
    con.execute("""
        CREATE OR REPLACE TABLE analysis_params (
            decision VARCHAR, name VARCHAR, value VARCHAR, unit VARCHAR,
            status VARCHAR, description VARCHAR, PRIMARY KEY (decision, name))""")
    for r in rows:
        con.execute("INSERT INTO analysis_params VALUES (?, ?, ?, ?, ?, ?)",
                    [r[c].strip() for c in PARAMS_COLUMNS])
    return len(rows)


def check(condition: bool, ok: str, fail: str) -> None:
    if not condition:
        raise CheckFailed(fail)
    print(f"  OK  {ok}")


def check_raw(con: duckdb.DuckDBPyConnection, snapshots: dict[str, Snapshot]) -> None:
    for source, s in snapshots.items():
        table = RAW_TABLES[source]
        columns = [r[0] for r in con.execute(f"DESCRIBE {table}").fetchall()]
        check(columns == s.header,
              f"{table}: {len(columns)} columns, identical to the csv-module header",
              f"{table}: DuckDB columns {columns} != csv header {s.header}")
        n = scalar(con, f"SELECT count(*) FROM {table}")
        manifest_n = int(s.manifest["row_count"])
        check(n == manifest_n == s.py_row_count,
              f"{table}: {n:,} rows = manifest row_count {manifest_n:,} = csv-module count {s.py_row_count:,}",
              f"{table}: DuckDB {n:,} rows, manifest {manifest_n:,}, csv module {s.py_row_count:,}")


def check_typed_and_join(con: duckdb.DuckDBPyConnection, snapshots: dict[str, Snapshot]) -> None:
    for source in snapshots:
        raw_n = scalar(con, f"SELECT count(*) FROM {RAW_TABLES[source]}")
        typed_n = scalar(con, f"SELECT count(*) FROM {TYPED_VIEWS[source]}")
        check(typed_n == raw_n, f"{TYPED_VIEWS[source]}: {typed_n:,} rows = raw",
              f"{TYPED_VIEWS[source]}: {typed_n:,} rows != raw {raw_n:,}")

    n_wells, n_distinct = con.execute(
        "SELECT count(*), count(DISTINCT idpozo) FROM fracture_per_well").fetchone()
    n_job_wells = scalar(con, "SELECT count(DISTINCT idpozo) FROM fracture_job")
    n_null_id = scalar(con, "SELECT count(*) FROM fracture_job WHERE idpozo IS NULL")
    check(n_wells == n_distinct == n_job_wells and n_null_id == 0,
          f"fracture_per_well: {n_wells:,} rows, unique idpozo, = distinct idpozo in fracture_job",
          f"fracture_per_well: {n_wells:,} rows, {n_distinct:,} distinct idpozo, "
          f"{n_job_wells:,} distinct in fracture_job, {n_null_id} NULL idpozo")

    before = scalar(con, "SELECT count(*) FROM production")
    after = scalar(con, "SELECT count(*) FROM production_fracture")
    check(after == before, f"production_fracture join: {before:,} rows before = {after:,} after (no fan-out)",
          f"production_fracture join fan-out: {before:,} rows before, {after:,} after")

    # Stage 3 evidence views: same grain as their sources.
    n_month = scalar(con, "SELECT count(*) FROM well_month")
    check(n_month == before, f"well_month: {n_month:,} rows = production",
          f"well_month: {n_month:,} rows != production {before:,}")
    n_summary, n_summary_distinct = con.execute(
        "SELECT count(*), count(DISTINCT idpozo) FROM well_summary").fetchone()
    n_prod_wells = scalar(con, "SELECT count(DISTINCT idpozo) FROM production")
    check(n_summary == n_summary_distinct == n_prod_wells,
          f"well_summary: {n_summary:,} rows, one per production idpozo",
          f"well_summary: {n_summary:,} rows, {n_summary_distinct:,} distinct, "
          f"{n_prod_wells:,} idpozo in production")

    s = snapshots["production"]
    for c in VOLUME_COLUMNS:
        if s.py_unparseable[c]:
            raise CheckFailed(f"{c}: {s.py_unparseable[c]} values the csv-module pass could not parse")
        duck = scalar(con, f"SELECT sum({c}) FROM production")
        exact = s.py_sums[c]
        rel = abs(Decimal(repr(duck)) - exact) / max(abs(exact), Decimal(1))
        check(rel <= Decimal(SUM_REL_TOLERANCE),
              f"sum({c}) DuckDB {duck:,.3f} = csv-module Decimal {exact:,.3f} (rel. diff {float(rel):.1e})",
              f"sum({c}) DuckDB {duck!r} != Decimal {exact} (rel. diff {float(rel):.3e})")


def print_cast_failures(con: duckdb.DuckDBPyConnection) -> None:
    rows = con.execute("SELECT table_name, column_name, data_type, n_raw_non_null, n_cast_failures "
                       "FROM cast_failures ORDER BY table_name, column_name").fetchall()
    print(f"  {'table':13s} {'column':30s} {'type':24s} {'raw non-NULL':>12s} {'failures':>9s}")
    for t, c, ty, n_raw, n_fail in rows:
        flag = "  <-- FAILURES" if n_fail else ""
        print(f"  {t:13s} {c:30s} {ty:24s} {n_raw:>12,} {n_fail:>9,}{flag}")


def format_value(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        return f"{int(value)}"
    return f"{value}"


def export_diagnostics(con: duckdb.DuckDBPyConnection, path: Path) -> list[tuple]:
    rows = con.execute("SELECT section, metric, value, detail, production_sha256, fracture_sha256 "
                       "FROM load_diagnostics").fetchall()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["section", "metric", "value", "detail", "production_sha256", "fracture_sha256"])
        for r in rows:
            w.writerow([r[0], r[1], format_value(r[2]), r[3] or "", r[4], r[5]])
    return rows


def print_diagnostics(rows: list[tuple]) -> None:
    section = None
    for sec, metric, value, detail, *_ in rows:
        if sec != section:
            print(f"\n  [{sec}]")
            section = sec
        shown = format_value(value)
        if value is not None and isinstance(value, float) and value.is_integer():
            shown = f"{int(value):,}"
        line = f"    {metric:62s} {shown:>10s}"
        if detail:
            line += f"   {detail}"
        print(line)


# --------------------------------------------------------------------------- main


def build(snapshot: str | None) -> None:
    print("Snapshot (manifest row per source, file verified against size and SHA-256):")
    snapshots = prepare_snapshots(snapshot)

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = DB_PATH.with_name(DB_PATH.name + ".tmp")
    csv_tmp_path = DIAGNOSTICS_CSV.with_name(DIAGNOSTICS_CSV.name + ".tmp")
    for stale in (tmp_path, tmp_path.with_name(tmp_path.name + ".wal"), csv_tmp_path):
        stale.unlink(missing_ok=True)  # derived leftovers of an interrupted run

    sql_files = sorted(SQL_DIR.glob("[0-9][0-9]_*.sql"))
    if not sql_files:
        raise CheckFailed(f"No SQL files in {SQL_DIR}")
    first_two, rest = sql_files[:2], sql_files[2:]  # 00_macros, 01_raw_tables

    con = duckdb.connect(str(tmp_path))
    try:
        for source, var in SOURCES.items():
            con.execute(f"SET VARIABLE {var} = ?", [snapshots[source].file_path.as_posix()])

        n_params = create_params_table(con)
        print(f"\nParameters: {n_params} rows from {PARAMS_PATH.relative_to(REPO_ROOT).as_posix()} "
              "-> table analysis_params")

        print("\nRaw layer:")
        run_sql_files(con, first_two)
        check_raw(con, snapshots)
        create_snapshot_log(con, snapshots)

        print("\nTyped views and diagnostics:")
        run_sql_files(con, rest)

        print("\nControl totals:")
        check_typed_and_join(con, snapshots)

        print("\nCast failures (non-NULL raw value that became NULL):")
        print_cast_failures(con)

        # Export from the temporary database BEFORE publishing it, to a temporary
        # CSV: if the export fails, nothing is replaced, so a new database never
        # sits next to a stale diagnostics CSV.
        rows = export_diagnostics(con, csv_tmp_path)
        con.execute("CHECKPOINT")
    except BaseException:
        con.close()
        tmp_path.unlink(missing_ok=True)
        csv_tmp_path.unlink(missing_ok=True)
        raise
    con.close()

    # Every check passed and the diagnostics are written: publish both. Each
    # os.replace is atomic; the database goes first so that if it fails (e.g. the
    # file is open elsewhere) the published CSV still describes the published DB.
    try:
        os.replace(tmp_path, DB_PATH)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        csv_tmp_path.unlink(missing_ok=True)
        raise
    os.replace(csv_tmp_path, DIAGNOSTICS_CSV)
    print("\nLoad diagnostics (table load_diagnostics, exported to "
          f"{DIAGNOSTICS_CSV.relative_to(REPO_ROOT).as_posix()}):")
    print_diagnostics(rows)
    print(f"\nDatabase: {DB_PATH.relative_to(REPO_ROOT).as_posix()}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--snapshot", metavar="YYYY-MM-DD",
                        help="load the manifest rows downloaded on this date (default: latest)")
    args = parser.parse_args(argv)
    try:
        build(args.snapshot)
    except (CheckFailed, duckdb.Error, OSError, KeyError, ValueError) as exc:
        print(f"\nFAILED ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    print("\nDone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
