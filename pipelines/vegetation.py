"""環境省 生物多様性センターの「現存植生図2024」（1/25,000 植生図）を取り込む。

配布物は G空間情報センターのデータセット biodic_veg2024 にある地域ブロックごとの GeoPackage
（全国で 12 ファイル、約 8.8GB）。

1. CKAN の API から配布物の一覧を取る
2. GeoPackage を取って、1 ポリゴン 1 行の Parquet にし、GeoPackage は消す（形は WKB、属性は原典のまま）
3. 取得の記録を data/vegetation/source_file.ndjson に書く

配布物の CKAN の last_modified が前回の記録と同じで Parquet があるものは取り直さない。

出力: data/vegetation/polygon/<ファイル名>.parquet、data/vegetation/source_file.ndjson

データソース: 「現存植生図2024」（環境省 生物多様性センター）
https://www.geospatial.jp/ckan/dataset/biodic_veg2024
"""

import json
import logging
import os
from pathlib import Path

import duckdb

from shared.fetch import fetch, fetch_file, replacing, write_atomic

logger = logging.getLogger("pipelines")

PACKAGE_URL = "https://www.geospatial.jp/ckan/api/3/action/package_show?id=biodic_veg2024"
USER_AGENT = "dataset-geospatial (+https://github.com/queria-io/dataset-geospatial)"
OUT = Path("data/vegetation")
POLYGON_DIR = OUT / "polygon"
SOURCE_FILES = OUT / "source_file.ndjson"
# GeoPackage の属性。変わっていたら止める
FIELDS = [
    "fid",
    "植生区分コード",
    "大区分コード",
    "中区分コード",
    "細区分コード",
    "凡例コード",
    "凡例名",
    "植生自然度",
    "植生自然度区分",
    "植生区分",
    "作成年度",
    "地域ブロック",
    "geom",
]


def resources() -> list[dict]:
    body = fetch(PACKAGE_URL, user_agent=USER_AGENT)
    return [r for r in json.loads(body)["result"]["resources"] if r["url"].endswith(".gpkg")]


def selected(file: str) -> bool:
    """VEGETATION_FILES（カンマ区切りのファイル名）があればそれだけにする。PR のビルド確認で使う。"""
    wanted = os.environ.get("VEGETATION_FILES")
    return not wanted or file in wanted.split(",")


def read_records() -> dict[str, dict]:
    if not SOURCE_FILES.exists():
        return {}
    return {r["file"]: r for r in map(json.loads, SOURCE_FILES.read_text().splitlines())}


def write_records(records: dict[str, dict]) -> None:
    lines = "".join(json.dumps(records[f], ensure_ascii=False) + "\n" for f in sorted(records))
    write_atomic(SOURCE_FILES, lines.encode())


def parquet_path(file: str) -> Path:
    return POLYGON_DIR / f"{Path(file).stem}.parquet"


def convert(gpkg: Path, out: Path) -> int:
    """GeoPackage を Parquet にする。形は WKB で持ち、型と列名は dbt で付ける。"""
    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial")
    columns = [c[0] for c in con.execute(f"DESCRIBE SELECT * FROM st_read('{gpkg}')").fetchall()]
    if columns != FIELDS:
        raise RuntimeError(f"{gpkg.name} の属性が想定と違う: {columns}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with replacing(out) as partial:
        con.execute(
            f"""
            COPY (SELECT * EXCLUDE (geom), st_aswkb(geom) AS geometry FROM st_read('{gpkg}'))
            TO '{partial}' (FORMAT parquet, COMPRESSION zstd)
            """
        )
    return con.execute(f"SELECT count(*) FROM '{out}'").fetchone()[0]


def download_vegetation() -> None:
    targets = [r for r in resources() if selected(r["url"].rsplit("/", 1)[1])]
    if not targets:
        raise RuntimeError("GeoPackage の配布物が見つからない")
    files = {r["url"].rsplit("/", 1)[1] for r in targets}
    for stale in set(POLYGON_DIR.glob("*.parquet")) - {parquet_path(f) for f in files}:
        stale.unlink()
    records = {f: r for f, r in read_records().items() if f in files}
    for resource in targets:
        file = resource["url"].rsplit("/", 1)[1]
        out = parquet_path(file)
        previous = records.get(file)
        if previous and previous.get("resource_modified") == resource["last_modified"] and out.exists():
            continue
        gpkg = OUT / "raw" / file
        gpkg.parent.mkdir(parents=True, exist_ok=True)
        record = fetch_file(resource["url"], gpkg, user_agent=USER_AGENT, timeout=600)
        rows = convert(gpkg, out)
        gpkg.unlink()
        records[file] = {
            "file": file,
            **record,
            "title": resource["name"].strip(),
            "description": resource.get("description") or None,
            "resource_modified": resource["last_modified"],
        }
        # 途中で止まっても、変換済みのファイルを次の実行で取り直さない
        write_records(records)
        logger.info(f"  {file}: {rows:,} ポリゴン")
    write_records(records)
