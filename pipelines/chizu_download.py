"""G空間情報センターから登記所備付地図の zip を取る。

法務省の地図は都道府県ごとの組織（moj-13tokyo など）に、1 市区町村（登記所）1 データセットで
載っている。過年度は moj-13tokyo-2024-2025 のような別の組織に移る。1 データセットに
前年と当年の 2 つの zip があり、ファイル名の末尾が年（13212-0128-2026.zip）。新しい年だけ取る。
ダウンロードにログインは要らない（S3 の署名付き URL へ転送される）。

出力:
- data/assets/<sha256>.zip（元の zip。fdl push がアセットとしてアップロードする）
- data/chizu/sources.ndjson（1 行 = 1 zip。出典の表示に使うデータセットのページ URL を持つ）

取得の記録（sha256・メディアタイプ・取得日時・ETag・Last-Modified）は fetch_file が返し、
pipelines/chizu.py が data/chizu/source_file.ndjson にまとめる。

データソース: 法務省 登記所備付地図データ（G空間情報センター）
https://front.geospatial.jp/
"""

import json
import logging
import os
import re
import zipfile
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode

from shared.fetch import content_length, fetch, fetch_file, write_atomic

logger = logging.getLogger("pipelines")

CKAN = "https://www.geospatial.jp/ckan"
USER_AGENT = "dataset-geospatial (+https://github.com/queria-io/dataset-geospatial)"
ZIP_DIR = Path("data/chizu/zip")
ASSETS = Path("data/assets")
# 公開中のアセットの置き場所
STORED = "https://data.queria.io/datasets/queria/geospatial/assets"
SOURCES = Path("data/chizu/sources.ndjson")
# 当年の組織だけを拾う（moj-13tokyo は拾い、moj-13tokyo-2024-2025 は拾わない）
ORGANIZATION = re.compile(r"moj-(\d{2})[a-z]+")
ZIP_NAME = re.compile(r"(\d{5})-(\d{4})-(\d{4})\.zip")
# 取り込む都道府県コード（カンマ区切り）。空なら全国
PREFECTURES = [code for code in os.environ.get("CHIZU_PREFECTURES", "").split(",") if code]


def ckan(action: str, **params) -> dict:
    body = fetch(f"{CKAN}/api/3/action/{action}?{urlencode(params)}", user_agent=USER_AGENT, timeout=120)
    return json.loads(body)["result"]


def organizations() -> list[str]:
    return [
        name
        for name in ckan("organization_list", limit=1000)
        if (m := ORGANIZATION.fullmatch(name)) and (not PREFECTURES or m.group(1) in PREFECTURES)
    ]


def latest_zip(package: dict) -> dict | None:
    """データセットの zip のうち、いちばん新しい年のもの。"""
    zips = [(m, r) for r in package["resources"] if (m := ZIP_NAME.search(r["url"]))]
    if not zips:
        return None
    match, resource = max(zips, key=lambda z: z[0].group(3))
    return {
        "file": match.group(0),
        "city_code": match.group(1),
        "registry_code": match.group(2),
        "year": int(match.group(3)),
        "title": package["title"],
        "page_url": f"{CKAN}/dataset/{package['name']}",
        "zip_url": resource["url"],
        "size": int(resource["size"]) if resource.get("size") else None,
    }


def sources() -> list[dict]:
    packages = [
        p
        for org in organizations()
        for p in ckan("package_search", fq=f"organization:{org}", rows=1000)["results"]
    ]
    return sorted((s for p in packages if (s := latest_zip(p))), key=lambda s: s["file"])


def asset_path(sha256: str) -> Path:
    return ASSETS / f"{sha256}.zip"


def is_stored(sha256: str) -> bool:
    """zip が公開中のアセットにあるか。"""
    try:
        return content_length(f"{STORED}/{sha256}", user_agent=USER_AGENT) > 0
    except HTTPError as error:
        if error.code == 404:
            return False
        raise


def fetch_zip(source: dict, previous: dict | None) -> dict:
    """zip を data/assets に置き、取得の記録（source_file の 1 行に file を足したもの）を返す。

    前回の zip が手元かアセットにあり、配布元で変わっていなければ、ダウンロードせずに前回の記録を返す。
    配布元は停止中も zip の URL に 200 でお知らせのページを返すので、zip として開けることを確かめる。
    """
    ZIP_DIR.mkdir(parents=True, exist_ok=True)
    ASSETS.mkdir(parents=True, exist_ok=True)
    kept = previous is not None and (asset_path(previous["sha256"]).exists() or is_stored(previous["sha256"]))
    path = ZIP_DIR / source["file"]
    record = fetch_file(
        source["zip_url"],
        path,
        previous=previous if kept else None,
        stored=kept,
        check=zipfile.is_zipfile,
        user_agent=USER_AGENT,
        timeout=300,
    )
    if path.exists():
        path.replace(asset_path(record["sha256"]))
    return {**record, "file": source["file"]}


def open_zip(sha256: str) -> Path:
    """data/assets の zip。手元に無ければ公開中のアセットから取得する。"""
    path = asset_path(sha256)
    if not path.exists():
        record = fetch_file(f"{STORED}/{sha256}", path, user_agent=USER_AGENT, timeout=300)
        if record["sha256"] != sha256:
            path.unlink()
            raise RuntimeError(f"アセットの sha256 が違う: {sha256}")
    return path


def list_moj() -> list[dict]:
    """取り込む zip の一覧を data/chizu/sources.ndjson に書いて返す。"""
    found = sources()
    if not found:
        raise RuntimeError(f"no zip found for prefectures {PREFECTURES or 'all'}")
    logger.info("  %d zip, %.2f GB", len(found), sum(s["size"] or 0 for s in found) / 1e9)
    SOURCES.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(SOURCES, "".join(json.dumps(s, ensure_ascii=False) + "\n" for s in found).encode())
    return found
