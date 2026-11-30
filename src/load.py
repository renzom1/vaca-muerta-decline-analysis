"""Build data/processed/vaca_muerta.duckdb from a manifest snapshot.

Stage 2 (load) and the database objects of stage 3 (profile): SQL is the
pipeline, and this script builds every table and view in sql/. The stage 3
script src/profile_data.py only reads the database.

Run from the repository root:

    .venv\\Scripts\\python src\\load.py [--snapshot YYYY-MM-DD]

Steps:

1. pick the manifest row of each source (latest by downloaded_at, or the one
   downloaded on --snapshot) and re-verify the file's size and SHA-256;
2. stream each CSV once with Python's csv module to get the header, the row
   count and, for production, exact Decimal sums of prod_pet / prod_gas /
   prod_agua (independent of DuckDB's parser);
3. in a temporary database file:
   a. load config/analysis_params.csv into the table analysis_params, the
      single home of every rule threshold (docs/decisions.md);
   b. run sql/NN_*.sql in name order: raw tables (00-01), typed views and
      stage 2 diagnostics (02-08), stage 3 evidence views (09-12), and the
      stage 3 rule tables and views: usable history, fit-usable months,
      well universe and exclusion funnel (13-16); the lateral-unverified flag
      used after the fit (17, decision 5.19);
4. check control totals and fail loudly on any mismatch: raw rows against
   the manifest, typed views against raw tables, no fan-out in joins, volume
   sums against the Decimal sums, and the grain and reconciliation of the
   stage 3 objects (one row per idpozo, funnel steps reconcile with stage 2);
5. write the diagnostics to a temporary CSV from the temporary database;
6. only after all of that, publish: replace vaca_muerta.duckdb, then
   reports/stage2_load_diagnostics.csv. On any failure both temporary files
   are removed and the previous database and CSV are left untouched.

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
from datetime import date, datetime, timezone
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
            loaded_at_utc TIMESTAMP, duckdb_version VARCHAR)""")
    # Plain TIMESTAMP in UTC, not TIMESTAMPTZ: DuckDB's Python client needs the
    # pytz package (not in requirements.txt) to fetch TIMESTAMPTZ values, so a
    # TIMESTAMPTZ column could not be read from Python. UTC loses nothing.
    loaded_at_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    for s in snapshots.values():
        m = s.manifest
        con.execute(
            "INSERT INTO snapshot_log VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [s.source, m["file_name"], m["sha256"], int(m["size_bytes"]), m["source_last_modified"],
             m["downloaded_at"], s.snapshot_date, int(m["row_count"]),
             scalar(con, f"SELECT count(*) FROM {RAW_TABLES[s.source]}"), loaded_at_utc, duckdb.__version__])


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


def check_universe(con: duckdb.DuckDBPyConnection) -> None:
    """Stage 3 funnel: one row per idpozo, steps reconcile, totals match stage 2."""
    n_wells = scalar(con, "SELECT count(DISTINCT idpozo) FROM production")
    n_rows = scalar(con, "SELECT count(*) FROM production")
    n_u, n_u_distinct = con.execute("SELECT count(*), count(DISTINCT idpozo) FROM well_universe").fetchone()
    check(n_u == n_u_distinct == n_wells, f"well_universe: {n_u:,} rows, one per production idpozo",
          f"well_universe: {n_u:,} rows, {n_u_distinct:,} distinct, {n_wells:,} idpozo in production")

    # 5.3 views: same grain as their sources.
    n_hist = scalar(con, "SELECT count(DISTINCT idpozo) FROM well_history")
    n_hist_rows = scalar(con, "SELECT count(*) FROM well_history")
    check(n_hist == n_hist_rows == n_wells, f"well_history: {n_hist_rows:,} rows, one per production idpozo",
          f"well_history: {n_hist_rows:,} rows, {n_hist:,} distinct, {n_wells:,} idpozo")
    n_fit_rows = scalar(con, "SELECT count(*) FROM well_month_fit")
    check(n_fit_rows == n_rows, f"well_month_fit: {n_fit_rows:,} rows = production",
          f"well_month_fit: {n_fit_rows:,} rows != production {n_rows:,}")
    bad_fit = scalar(con, """SELECT count(*) FROM well_month_fit
                             WHERE is_fit_usable IS DISTINCT FROM (fit_exclusion_reason IS NULL)
                                OR (is_fit_usable AND (NOT is_producing OR NOT in_usable_history))""")
    check(bad_fit == 0, "well_month_fit: every month is usable xor has an exclusion reason; usable months "
                        "are producing and within usable history",
          f"well_month_fit: {bad_fit} rows with inconsistent is_fit_usable / reason")

    bad = scalar(con, """SELECT count(*) FROM well_universe
                         WHERE in_hindcast IS DISTINCT FROM (exclusion_step IS NULL)
                            OR in_fit_universe IS DISTINCT FROM (exclusion_step IS NULL OR exclusion_step = 7)
                            OR (exclusion_step IS NOT NULL AND exclusion_reason IS NULL)
                            OR n_fit_usable_months > n_producing_months_usable""")
    check(bad == 0, "well_universe: steps, reasons, fit/hindcast flags consistent; usable <= producing months",
          f"well_universe: {bad} wells with inconsistent exclusion_step / reason / flags / month counts")

    f = con.execute("SELECT step_number, wells_in, wells_excluded, wells_out, rows_out_all "
                    "FROM universe_funnel ORDER BY step_number").fetchall()
    check(f[0][1] == f[0][3] == n_wells and f[0][2] == 0 and f[0][4] == n_rows,
          f"funnel step 0: {n_wells:,} idpozo and {n_rows:,} rows = stage 2 totals",
          f"funnel step 0 {f[0]} != {n_wells:,} idpozo / {n_rows:,} rows")
    for prev, cur in zip(f, f[1:]):
        if not (cur[1] == prev[3] and cur[3] == cur[1] - cur[2]):
            raise CheckFailed(f"funnel does not reconcile at step {cur[0]}: {prev} -> {cur}")
    total_excluded = sum(r[2] for r in f)
    n_hindcast = scalar(con, "SELECT count(*) FROM well_universe WHERE in_hindcast")
    n_fit = scalar(con, "SELECT count(*) FROM well_universe WHERE in_fit_universe")
    step6 = next(r for r in f if r[0] == 6)
    check(f[-1][3] == n_hindcast and total_excluded + n_hindcast == n_wells and step6[3] == n_fit,
          f"funnel reconciles: {total_excluded:,} excluded + {n_hindcast:,} hindcast = {n_wells:,} idpozo; "
          f"step 6 out = fit universe ({n_fit:,})",
          f"funnel: final {f[-1][3]:,}, hindcast {n_hindcast:,}, step 6 {step6[3]:,}, fit {n_fit:,}, "
          f"excluded {total_excluded:,}, total {n_wells:,}")

    fit_rows = scalar(con, """SELECT count(*) FROM production
                              WHERE idpozo IN (SELECT idpozo FROM well_universe WHERE in_fit_universe)""")
    check(fit_rows == step6[4], f"fit universe rows: {fit_rows:,} = production rows of its wells",
          f"fit universe rows: funnel {step6[4]:,} != production {fit_rows:,}")

    n_cand = scalar(con, "SELECT count(*) FROM ev_candidate_wells")
    check(f[3][3] == n_cand, f"funnel step 3 ({f[3][3]:,}) = stage 3 evidence candidate wells",
          f"funnel step 3 {f[3][3]:,} != candidate wells {n_cand:,}")

    n_vm = scalar(con, "SELECT count(*) FROM well_universe WHERE pass_formation")
    n_overlap = scalar(con, "SELECT sum(wells) FROM universe_exclusion_overlap")
    check(n_overlap == n_vm, f"universe_exclusion_overlap covers all {n_vm:,} Vaca Muerta idpozo",
          f"universe_exclusion_overlap sums {n_overlap:,} != {n_vm:,} Vaca Muerta idpozo")


def print_funnel(con: duckdb.DuckDBPyConnection) -> None:
    rows = con.execute("SELECT step_number, step_name, wells_in, wells_excluded, wells_out, rows_out_all, "
                       "rows_out_usable, exclusion_reasons FROM universe_funnel ORDER BY step_number").fetchall()
    print(f"  {'step':40s} {'in':>6s} {'excl.':>6s} {'out':>6s} {'rows out':>9s} {'usable':>8s}")
    for k, name, w_in, w_ex, w_out, r_all, r_use, reasons in rows:
        print(f"  {k} {name:38s} {w_in:>6,} {w_ex:>6,} {w_out:>6,} {r_all:>9,} {r_use:>8,}")
        if reasons:
            print(f"      excluded: {reasons}")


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


def check_lateral_flag(con: duckdb.DuckDBPyConnection) -> None:
    """Grain of well_lateral_flag: one row per idpozo passing funnel steps 1-4."""
    n, n_distinct, n_flag = con.execute("""SELECT count(*), count(DISTINCT idpozo),
                                                  count(*) FILTER (WHERE flag_lateral_unverified)
                                           FROM well_lateral_flag""").fetchone()
    n_expected = scalar(con, """SELECT count(*) FROM well_universe
                                WHERE pass_formation AND pass_shale AND pass_start AND pass_lateral""")
    check(n == n_distinct == n_expected,
          f"well_lateral_flag: {n:,} rows, one per well passing steps 1-4; {n_flag} flagged",
          f"well_lateral_flag: {n:,} rows, {n_distinct:,} distinct, {n_expected:,} expected")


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

        print("\nWell universe (stage 3 funnel; first failing step counts):")
        check_universe(con)
        print_funnel(con)

        print("\nLateral-unverified flag (5.19; used only after the fit):")
        check_lateral_flag(con)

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
