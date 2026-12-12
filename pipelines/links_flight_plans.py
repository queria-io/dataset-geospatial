"""Project LINKS の月別飛行計画を1ファイルずつ Parquet に変換する。"""

import json
import logging
import re
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

from pipelines.links import (
    API,
    DATA,
    PAGE,
    USER_AGENT,
    download_file,
    file_name,
    parse_spec,
    resource_url,
)
from pipelines.source_file import write_source_files
from shared.fetch import fetch, replacing, write_atomic

logger = logging.getLogger("pipelines")

PACKAGES = {
    "links-mujinkoukuukihikoukeikaku-2024": 2024,
    "links-mujinkoukuukihikoukeikaku-2025_": 2025,
}
FIRST_LAST_MONTH = {2024: (202212, 202406), 2025: (202407, 202506)}
SPLIT_MONTHS = {202503, 202504, 202505, 202506}
FLIGHT_FILE = re.compile(r"01_\d+_hikoukeikaku_(\d{4})(\d{2})(?:_(\d+))?\.geojson")
OUTPUT = DATA / "flight_plans"
CONVERSION_VERSION = 1


def column_key(name: str) -> str:
    return "".join(unicodedata.normalize("NFKC", name).split()).casefold()


def flight_columns(fields: list[dict]) -> dict[str, dict]:
    return {
        field["name"].lower(): field
        for field in fields
        if field["name"].lower() != "geometry"
    }


def quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def convert_flight_file(
    con: duckdb.DuckDBPyConnection,
    path: Path,
    output: Path,
    fields: list[dict],
    release_year: int,
    source_month: date,
    source_sha256: str,
) -> None:
    source_columns = {
        column_key(row[0]): row[0]
        for row in con.execute("describe select * from st_read(?)", [str(path)]).fetchall()
    }
    geometry = source_columns.pop("geom")
    source_columns.pop("ogc_fid", None)
    selects = []
    for name, field in flight_columns(fields).items():
        actual = source_columns.pop(column_key(field["title"]), None)
        if actual is None:
            actual = source_columns.pop(column_key(field["name"]), None)
        if actual is None:
            raise ValueError(f"{path.name}: missing field {field['name']}")
        value = f"nullif(trim(cast({quote_identifier(actual)} as varchar)), '')"
        if name == "no" or "0or1" in (field.get("masking") or ""):
            value = f"cast({value} as integer)"
        elif field.get("unit") in {"度", "分", "km/h", "m", "人"}:
            value = f"cast({value} as double)"
        selects.append(f"{value} as {quote_identifier(name)}")
    if source_columns:
        raise ValueError(f"{path.name}: fields missing from the published specification: {list(source_columns.values())}")
    selects.extend([
        f"{quote_identifier(geometry)} as geometry",
        "?::integer as release_year",
        "?::date as source_month",
        "?::varchar as source_sha256",
    ])
    with replacing(output) as partial:
        con.execute(
            f"copy (select {', '.join(selects)} from st_read(?)) to ? (format parquet, compression zstd)",
            [release_year, source_month, source_sha256, str(path), str(partial)],
        )


def flight_resources(urls: dict[str, str], release_year: int) -> list[tuple[str, date]]:
    resources = []
    parts = defaultdict(set)
    for name in sorted(urls):
        if not name.startswith("01_"):
            continue
        match = FLIGHT_FILE.fullmatch(name)
        if match is None:
            raise ValueError(f"Unexpected flight plan filename: {name}")
        month = date(int(match[1]), int(match[2]), 1)
        resources.append((name, month))
        month_number = month.year * 100 + month.month
        part = int(match[3]) if match[3] else 0
        if part in parts[month_number]:
            raise ValueError(f"Repeated flight plan part: {name}")
        parts[month_number].add(part)

    first, last = FIRST_LAST_MONTH[release_year]
    for year in range(first // 100, last // 100 + 1):
        for month in range(1, 13):
            number = year * 100 + month
            if first <= number <= last:
                expected = {1, 2} if number in SPLIT_MONTHS else {0}
                if parts[number] != expected:
                    raise ValueError(f"Incomplete flight plan release {release_year}, month {number}: {parts[number]}")
    return resources


def download_flight_plans() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    sources = []
    with duckdb.connect() as con:
        con.install_extension("spatial")
        con.load_extension("spatial")
        for package, release_year in PACKAGES.items():
            meta = json.loads(fetch(API + package, user_agent=USER_AGENT))["result"]
            resources = {file_name(resource["url"]): resource for resource in meta["resources"]}
            urls = {name: resource_url(resource["url"]) for name, resource in resources.items()}
            spec_name, = (name for name in urls if name.startswith("99_") and name.endswith(".xlsx"))
            folder = OUTPUT / str(release_year)
            folder.mkdir(exist_ok=True)
            spec_path = folder / spec_name
            specification = download_file(urls[spec_name], spec_path)
            fields = parse_spec(spec_path)["01_"]
            for name, source_month in flight_resources(urls, release_year):
                path = folder / name
                receipt = path.with_suffix(".json")
                metadata = resources[name]
                revision = {
                    "resource_id": metadata["id"],
                    "modified": metadata.get("last_modified"),
                    "bytes": metadata.get("size"),
                    "spec_sha256": specification["sha256"],
                    "conversion_version": CONVERSION_VERSION,
                }
                if receipt.is_file():
                    saved = json.loads(receipt.read_text())
                    if saved["revision"] == revision and Path(saved["source"]["paths"][0]).is_file():
                        sources.append(saved["source"])
                        continue

                logger.info("  %s/%s", package, name)
                source = download_file(urls[name], path)
                output = path.with_name(f"{path.stem}-{source['sha256']}-{specification['sha256']}-v{CONVERSION_VERSION}.parquet")
                convert_flight_file(con, path, output, fields, release_year, source_month, source["sha256"])
                source = {**source, "page_url": PAGE + package, "paths": [str(output)]}
                write_atomic(receipt, json.dumps({"revision": revision, "source": source}))
                sources.append(source)
                path.unlink()
    with TemporaryDirectory(dir=OUTPUT) as temporary:
        manifest = Path(temporary) / "source_file.parquet"
        write_source_files(sources, manifest)
        manifest.replace(OUTPUT / manifest.name)
