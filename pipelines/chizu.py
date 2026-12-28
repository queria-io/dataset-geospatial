"""法務省 登記所備付地図データを取り込む。

1. list: G空間情報センターから取り込む zip の一覧を取る
2. download / convert: zip を data/assets に取り、1 筆 1 行の Parquet にする

zip はアセットとして公開する。前回の zip が手元かアセットにあれば、ETag・Last-Modified の条件付き GET で
変わったものだけをダウンロードする。変わっていない zip は、Parquet があれば変換もしない。
全国の zip は約 100GB あり、初回は同じだけの空き容量が要る。公開したあとは data/assets を消してよい。

出力: data/assets/<sha256>.zip、 data/chizu/parcel/<zip の名前>.parquet、data/chizu/sources.ndjson、
data/chizu/source_file.ndjson（取り込んだ zip ごとの取得の記録。Parquet を作ったときの記録を残す）
"""

import json
import logging
from multiprocessing import Pool
from pathlib import Path

import pyarrow.parquet as pq

from pipelines.chizu_convert import SCHEMA, convert
from pipelines.chizu_download import fetch_zip, list_moj, open_zip
from shared.fetch import write_atomic

logger = logging.getLogger("pipelines")

PARCEL_DIR = Path("data/chizu/parcel")
SOURCE_FILES = Path("data/chizu/source_file.ndjson")


def parquet_path(file: str) -> Path:
    return PARCEL_DIR / f"{Path(file).stem}.parquet"


def converted(file: str) -> bool:
    """今の列で書いた Parquet があるか。列を足したときは古い Parquet を作り直す。"""
    path = parquet_path(file)
    return path.exists() and pq.read_schema(path).equals(SCHEMA)


def read_records() -> dict[str, dict]:
    if not SOURCE_FILES.exists():
        return {}
    return {r["file"]: r for r in map(json.loads, SOURCE_FILES.read_text().splitlines())}


def write_records(records: dict[str, dict]) -> None:
    lines = "".join(json.dumps(records[f], ensure_ascii=False) + "\n" for f in sorted(records))
    write_atomic(SOURCE_FILES, lines.encode())


def fetch_and_convert(task: tuple[dict, dict | None]) -> tuple[dict, dict, int | None]:
    """zip を取り、中身が変わったか Parquet が無ければ変換する。変換しなければ行数は None。"""
    source, previous = task
    record = fetch_zip(source, previous)
    if previous and previous["sha256"] == record["sha256"] and converted(source["file"]):
        return source, record, None
    return source, record, convert(open_zip(record["sha256"]), parquet_path(source["file"]))


def convert_all(sources: list[dict]) -> None:
    """変わった zip を取り、変わったものと Parquet（今の列のもの）の無いものを変換する。今回の一覧に無い Parquet と記録は消す。

    並列は zip 単位にする。1 本の中の XML を並列にすると、親が筆の行を受け取って
    表にするところで 1 コアに詰まる。
    """
    wanted = {parquet_path(s["file"]) for s in sources}
    for stale in set(PARCEL_DIR.glob("*.parquet")) - wanted:
        stale.unlink()
    files = {s["file"] for s in sources}
    records = {f: r for f, r in read_records().items() if f in files}
    todo = [(s, records.get(s["file"])) for s in sources]
    with Pool() as pool:
        for done, (source, record, rows) in enumerate(pool.imap_unordered(fetch_and_convert, todo), 1):
            records[source["file"]] = record
            # 途中で止まっても、変換済みの zip を次の実行で取り直さない
            write_records(records)
            result = "変わっていない" if rows is None else f"{rows} 筆"
            logger.info("  [%d/%d] %s %s: %s", done, len(todo), source["file"], source["title"], result)
    write_records(records)


def download_chizu() -> None:
    convert_all(list_moj())
