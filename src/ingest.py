"""Stage 1 (ingest): download the source files into data/raw/ and record them in data/manifest.csv.

Run from the repository root:

    .venv\\Scripts\\python src\\ingest.py [--source production|fracture|dictionary] [--force]

Standard library only. For each source the script:

1. resolves the current download URL and metadata from the upstream CKAN API
   (datos.energia.gob.ar), by resource id;
2. streams the file to ``<final name>.part`` while hashing it (SHA-256);
   a network-level failure deletes the ``.part`` file;
3. validates the content (encoding, delimiter, key columns, ragged rows, row count);
   a content failure renames the file to ``<final name>.rejected`` for inspection;
4. renames to the final, date-stamped name and only then appends a manifest row.

Nothing that already exists in data/raw/ is ever overwritten, moved or deleted.
"""

from __future__ import annotations

import argparse
import codecs
import csv
import hashlib
import json
import sys
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = REPO_ROOT / "data" / "raw"
MANIFEST_PATH = REPO_ROOT / "data" / "manifest.csv"

MANIFEST_COLUMNS = [
    "source",
    "resource_id",
    "url",
    "source_last_modified",
    "downloaded_at",
    "file_name",
    "size_bytes",
    "sha256",
    "row_count",
]

CKAN_API = "https://datos.energia.gob.ar/api/3/action/resource_show?id={resource_id}"
USER_AGENT = "vaca-muerta-decline-analysis/ingest (Python urllib)"
CHUNK_BYTES = 1024 * 1024
TIMEOUT_SECONDS = 120
SNIFF_BYTES = 64 * 1024
SNIFF_LINES = 20
CANDIDATE_DELIMITERS = ",;\t|"

# Raise the csv field size limit: free-text fields (observaciones) can be long.
csv.field_size_limit(16 * 1024 * 1024)


@dataclass(frozen=True)
class CkanCsvSource:
    """A CSV resource on the upstream CKAN portal, identified by resource id."""

    name: str
    file_stem: str
    resource_id: str
    dataset_page: str
    key_columns: tuple[str, ...]
    track_period: bool = False  # report min/max (anio, mes) while streaming


@dataclass(frozen=True)
class PinnedFileSource:
    """A non-CSV file pinned to a fixed URL (e.g. a git commit)."""

    name: str
    file_stem: str
    extension: str
    resource_id: str
    url: str
    source_last_modified: str


SOURCES: dict[str, CkanCsvSource | PinnedFileSource] = {
    "production": CkanCsvSource(
        name="production",
        file_stem="production_unconventional",
        resource_id="b5b58cdc-9e07-41f9-b392-fb9ec68b0725",
        dataset_page="https://datos.energia.gob.ar/dataset/produccion-de-petroleo-y-gas-por-pozo",
        key_columns=(
            "idpozo", "anio", "mes", "prod_pet", "prod_gas", "prod_agua", "tef",
            "tipopozo", "tipoestado", "empresa", "formacion", "areapermisoconcesion",
            "areayacimiento", "sub_tipo_recurso", "coordenadax", "coordenaday",
        ),
        track_period=True,
    ),
    "fracture": CkanCsvSource(
        name="fracture",
        file_stem="fracture_adjunto_iv",
        resource_id="2280ad92-6ed3-403e-a095-50139863ab0d",
        dataset_page="https://datos.energia.gob.ar/dataset/datos-de-fractura-de-pozos-adjunto-iv",
        key_columns=(
            "idpozo", "formacion_productiva", "longitud_rama_horizontal_m",
            "cantidad_fracturas", "arena_bombeada_nacional_tn",
            "arena_bombeada_importada_tn", "agua_inyectada_m3",
            "fecha_inicio_fractura", "fecha_fin_fractura",
        ),
    ),
    "dictionary": PinnedFileSource(
        name="production_dictionary",
        file_stem="production_dictionary",
        extension=".md",
        resource_id="595c090",
        url=(
            "https://raw.githubusercontent.com/datosenergia/"
            "produccion-de-petroleo-y-gas-por-pozo/"
            "595c0905c606a0da16360065992210ce9dbe7dfb/README.md"
        ),
        source_last_modified="2022-09-28T22:26:59+00:00",  # date of the pinned commit
    ),
}


class IngestError(Exception):
    """Network-level failure: the partial file is deleted."""


class ValidationError(Exception):
    """Content-level failure: the file is kept as .rejected for inspection."""


@dataclass
class CsvReport:
    encoding: str = ""
    delimiter: str = ""
    columns: list[str] = field(default_factory=list)
    row_count: int = 0
    period_min: tuple[int, int] | None = None
    period_max: tuple[int, int] | None = None
    period_unparseable: int = 0


# --------------------------------------------------------------------------- helpers


def _request(url: str) -> urllib.request.Request:
    return urllib.request.Request(url, headers={"User-Agent": USER_AGENT})


def ckan_resource(resource_id: str) -> dict:
    """Current metadata of a CKAN resource (url, last_modified, size)."""
    url = CKAN_API.format(resource_id=resource_id)
    with urllib.request.urlopen(_request(url), timeout=TIMEOUT_SECONDS) as resp:
        if resp.status != 200:
            raise IngestError(f"CKAN API returned HTTP {resp.status} for {url}")
        payload = json.load(resp)
    if not payload.get("success"):
        raise IngestError(f"CKAN API error for resource {resource_id}: {payload.get('error')}")
    result = payload["result"]
    if result.get("state") != "active":
        raise IngestError(f"Resource {resource_id} is not active (state={result.get('state')})")
    return result


def https(url: str) -> str:
    """The portal publishes http:// download URLs; the same host serves HTTPS."""
    return "https://" + url[len("http://"):] if url.startswith("http://") else url


def target_path(stem: str, extension: str, now: datetime, force: bool) -> Path | None:
    """Date-stamped path; None if today's snapshot exists and --force was not given."""
    path = RAW_DIR / f"{stem}_{now:%Y-%m-%d}{extension}"
    if not path.exists():
        return path
    if not force:
        return None
    path = RAW_DIR / f"{stem}_{now:%Y-%m-%d}_{now:%H%M%S}{extension}"
    if path.exists():
        raise IngestError(f"{path.name} already exists; wait a second and retry")
    return path


def unique_path(path: Path) -> Path:
    """`path` if free, else `path` with a numeric suffix (never overwrite)."""
    candidate, n = path, 1
    while candidate.exists():
        candidate = path.with_name(f"{path.name}.{n}")
        n += 1
    return candidate


def download(url: str, part_path: Path) -> tuple[int, str]:
    """Stream `url` to `part_path`, hashing as it goes. Returns (size_bytes, sha256)."""
    sha = hashlib.sha256()
    size = 0
    with urllib.request.urlopen(_request(url), timeout=TIMEOUT_SECONDS) as resp:
        if resp.status != 200:
            raise IngestError(f"HTTP {resp.status} for {url}")
        content_length = resp.headers.get("Content-Length")
        with open(part_path, "xb") as out:
            while chunk := resp.read(CHUNK_BYTES):
                out.write(chunk)
                sha.update(chunk)
                size += len(chunk)
    if size == 0:
        raise IngestError(f"Empty response from {url}")
    if content_length is not None and int(content_length) != size:
        raise IngestError(f"Truncated download: Content-Length={content_length}, received {size} bytes")
    print(f"  Content-Length:   {content_length if content_length is not None else '(not sent)'}")
    return size, sha.hexdigest()


def detect_encoding(path: Path) -> str:
    """Strict, streaming encoding check. Only UTF-8 (with or without BOM) is accepted."""
    with open(path, "rb") as f:
        has_bom = f.read(3) == codecs.BOM_UTF8
        f.seek(0)
        decoder = codecs.getincrementaldecoder("utf-8")(errors="strict")
        offset = 0
        try:
            while chunk := f.read(CHUNK_BYTES):
                decoder.decode(chunk)
                offset += len(chunk)
            decoder.decode(b"", final=True)
        except UnicodeDecodeError as exc:
            # Report what it might be instead, but do not adapt silently.
            f.seek(0)
            sample = f.read(SNIFF_BYTES)
            guess = "cp1252" if _decodes(sample, "cp1252") else "unknown"
            raise ValidationError(
                f"Not valid UTF-8 near byte {offset + exc.start} ({exc.reason}); "
                f"looks like {guess}. Encoding needs a decision before loading."
            ) from exc
    return "utf-8-sig" if has_bom else "utf-8"


def _decodes(data: bytes, encoding: str) -> bool:
    try:
        data.decode(encoding)
        return True
    except UnicodeDecodeError:
        return False


def detect_delimiter(path: Path, encoding: str) -> str:
    with open(path, encoding=encoding, newline="") as f:
        sample = f.read(SNIFF_BYTES)
    # Sniff on the first few whole lines only: a cut-off last line or a ragged row
    # further down would otherwise make the sniffer fail with a misleading message.
    sample = "".join(sample.splitlines(keepends=True)[:SNIFF_LINES])
    try:
        return csv.Sniffer().sniff(sample, delimiters=CANDIDATE_DELIMITERS).delimiter
    except csv.Error as exc:
        raise ValidationError(
            f"Could not detect the delimiter from the first {SNIFF_LINES} lines ({exc}); "
            "the file may not be delimited text or its first rows may be ragged"
        ) from exc


def validate_csv(path: Path, source: CkanCsvSource) -> CsvReport:
    """Stream the CSV once: header, key columns, ragged rows, row count, period range."""
    report = CsvReport()
    report.encoding = detect_encoding(path)
    report.delimiter = detect_delimiter(path, report.encoding)

    with open(path, encoding=report.encoding, newline="") as f:
        reader = csv.reader(f, delimiter=report.delimiter)
        try:
            header = next(reader)
        except StopIteration as exc:
            raise ValidationError("File has no header row") from exc
        report.columns = [c.strip() for c in header]

        missing = [c for c in source.key_columns if c not in report.columns]
        if missing:
            extra = [c for c in report.columns if c not in source.key_columns]
            raise ValidationError(
                f"Key columns missing from header: {missing}. "
                f"Columns present but not in the key list: {extra}"
            )
        duplicated = sorted({c for c in report.columns if report.columns.count(c) > 1})
        if duplicated:
            raise ValidationError(f"Duplicated column names in header: {duplicated}")

        n_cols = len(report.columns)
        i_anio = report.columns.index("anio") if source.track_period else -1
        i_mes = report.columns.index("mes") if source.track_period else -1
        for record in reader:
            if len(record) != n_cols:
                raise ValidationError(
                    f"Ragged row: record {report.row_count + 1} (ending at line {reader.line_num}) "
                    f"has {len(record)} fields, header has {n_cols}"
                )
            report.row_count += 1
            if source.track_period:
                try:
                    period = (int(record[i_anio]), int(record[i_mes]))
                except ValueError:
                    report.period_unparseable += 1
                    continue
                if report.period_min is None or period < report.period_min:
                    report.period_min = period
                if report.period_max is None or period > report.period_max:
                    report.period_max = period

    if report.row_count == 0:
        raise ValidationError("File has a header but no data rows")
    return report


def append_manifest(row: dict) -> None:
    with open(MANIFEST_PATH, encoding="utf-8", newline="") as f:
        header = next(csv.reader(f), None)
    if header != MANIFEST_COLUMNS:
        raise IngestError(f"Manifest header {header} does not match expected {MANIFEST_COLUMNS}")
    with open(MANIFEST_PATH, "a", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, fieldnames=MANIFEST_COLUMNS, lineterminator="\n").writerow(row)


# --------------------------------------------------------------------------- per source


def ingest(source: CkanCsvSource | PinnedFileSource, force: bool) -> bool:
    """Download, validate and record one source. Returns False if skipped."""
    print(f"\n=== {source.name}")
    now = datetime.now().astimezone()

    if isinstance(source, CkanCsvSource):
        meta = ckan_resource(source.resource_id)
        url = https(meta["url"])
        source_last_modified = meta.get("last_modified") or ""
        ckan_size = meta.get("size")
        extension = ".csv"
        print(f"  Title:            {meta.get('name')}")
        print(f"  Dataset page:     {source.dataset_page}")
    else:
        url, source_last_modified, ckan_size = source.url, source.source_last_modified, None
        extension = source.extension

    final_path = target_path(source.file_stem, extension, now, force)
    if final_path is None:
        print(f"  SKIPPED: {source.file_stem}_{now:%Y-%m-%d}{extension} already exists "
              "(use --force for a second same-day snapshot)")
        return False

    print(f"  URL:              {url}")
    print(f"  Source modified:  {source_last_modified}")

    part_path = final_path.with_name(final_path.name + ".part")
    try:
        size, sha256 = download(url, part_path)
    except BaseException:
        part_path.unlink(missing_ok=True)  # network-level failure: our own partial file only
        raise

    print(f"  Size:             {size:,} bytes")
    print(f"  SHA-256:          {sha256}")
    if ckan_size not in (None, "") and int(ckan_size) != size:
        print(f"  WARNING: size differs from CKAN metadata ({int(ckan_size):,} bytes); "
              "metadata may lag a frequently updated file")

    row_count: int | str = ""
    try:
        if isinstance(source, CkanCsvSource):
            report = validate_csv(part_path, source)
            row_count = report.row_count
            print(f"  Encoding:         {report.encoding}")
            print(f"  Delimiter:        {report.delimiter!r}")
            print(f"  Rows (data):      {report.row_count:,}")
            print(f"  Columns ({len(report.columns)}):     {', '.join(report.columns)}")
            print(f"  Key columns:      all {len(source.key_columns)} present")
            if source.track_period:
                lo, hi = report.period_min, report.period_max
                print(f"  Period (anio,mes): {lo[0]}-{lo[1]:02d} .. {hi[0]}-{hi[1]:02d}"
                      if lo and hi else "  Period (anio,mes): (none parseable)")
                if report.period_unparseable:
                    print(f"  WARNING: {report.period_unparseable:,} rows with non-integer anio/mes")
        else:
            print(f"  Encoding:         {detect_encoding(part_path)}")
    except ValidationError:
        rejected = unique_path(final_path.with_name(final_path.name + ".rejected"))
        part_path.rename(rejected)
        print(f"  REJECTED: kept as {rejected.relative_to(REPO_ROOT)} for inspection; not in manifest")
        raise

    part_path.rename(final_path)
    append_manifest({
        "source": source.name,
        "resource_id": source.resource_id,
        "url": url,
        "source_last_modified": source_last_modified,
        "downloaded_at": now.isoformat(timespec="seconds"),
        "file_name": final_path.name,
        "size_bytes": size,
        "sha256": sha256,
        "row_count": row_count,
    })
    print(f"  Saved:            {final_path.relative_to(REPO_ROOT)} (recorded in manifest)")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", choices=sorted(SOURCES), action="append",
                        help="source to ingest (repeatable); default: all")
    parser.add_argument("--force", action="store_true",
                        help="if today's snapshot exists, write another with a time suffix")
    args = parser.parse_args(argv)

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    names = args.source or list(SOURCES)
    try:
        for name in names:
            ingest(SOURCES[name], args.force)
    except (IngestError, ValidationError, OSError) as exc:
        print(f"\nFAILED ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    print("\nDone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
