"""Project LINKS の公開ファイルと取得履歴を、CKAN リソース ID で照合する。"""

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.fetch import fetch  # noqa: E402

CATALOG_API = "https://www.geospatial.jp/ckan/api/3/action/package_search"
PAGE_SIZE = 50
BROCHURE_ID = "e7fd81b3-d542-4b6e-8b87-17ca60106d7e"
# 旧版の事故データは対応する新版に収録されるため、既存の取り込みでは新版を使う。
SUPERSEDED = {
    "b5079252-fb77-4e42-8a91-0bd62f845b70": "b6142a98-9725-44e2-abde-7bb45e34b497",
}


def catalog_result(payload: dict) -> dict:
    if not payload.get("success"):
        raise ValueError("G空間情報センターの CKAN API がエラーを返しました")
    return payload["result"]


def catalog_packages(snapshot: Path | None) -> list[dict]:
    if snapshot is not None:
        result = catalog_result(json.loads(snapshot.read_bytes()))
        packages = result["results"]
        if result["count"] != len(packages):
            raise ValueError("保存した CKAN 応答に全パッケージが含まれていません")
        return packages

    packages = []
    while True:
        query = urlencode({
            "fq": "organization:sosei-joho",
            "sort": "name asc",
            "start": len(packages),
            "rows": PAGE_SIZE,
        })
        result = catalog_result(json.loads(fetch(
            f"{CATALOG_API}?{query}",
            user_agent="dataset-geospatial (+https://github.com/queria-io/dataset-geospatial)",
            timeout=60,
        )))
        packages.extend(result["results"])
        if len(packages) >= result["count"]:
            return packages
        if not result["results"]:
            raise ValueError("CKAN API から全パッケージを取得できませんでした")


def manifest_resource_ids(path: Path) -> set[str]:
    with duckdb.connect() as connection:
        urls = connection.execute("SELECT url FROM read_parquet(?)", [str(path)]).fetchall()
    resource_ids = set()
    for (url,) in urls:
        if url is None:
            continue
        segments = urlsplit(url).path.split("/")
        if "resource" in segments[:-1]:
            resource_ids.add(segments[segments.index("resource") + 1])
    return resource_ids


def coverage(packages: list[dict], resource_ids: set[str]) -> list[dict]:
    rows = []
    for package in sorted(packages, key=lambda item: item["name"]):
        for resource in sorted(package["resources"], key=lambda item: item["position"]):
            resource_id = resource["id"]
            if resource_id == BROCHURE_ID:
                continue
            replacement_id = SUPERSEDED.get(resource_id)
            filename = urlsplit(resource["url"]).path.rsplit("/", 1)[-1].removeprefix("www.geospatial.jp")
            if resource_id in resource_ids:
                status = "ingested"
            elif replacement_id in resource_ids:
                status = "superseded"
            else:
                status = "unmatched"
            rows.append({
                "package": package["name"],
                "filename": filename,
                "kind": "specification" if filename.startswith("99_") and filename.endswith(".xlsx") else "data",
                "resource_id": resource_id,
                "bytes": resource["size"],
                "status": status,
                "replacement_id": replacement_id,
                "url": resource["url"],
            })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, help="保存済みの CKAN package_search 応答 JSON")
    parser.add_argument("--manifest", type=Path, action="append", help="照合する取得履歴 Parquet。複数指定できます")
    parser.add_argument("--json", action="store_true", help="集計とファイルごとの照合結果を JSON で出力")
    args = parser.parse_args()
    if args.manifest is None:
        args.manifest = [Path("data/links/source_file.parquet")]
        flight_manifest = Path("data/links/flight_plans/source_file.parquet")
        if flight_manifest.is_file():
            args.manifest.append(flight_manifest)
    resource_ids = set()
    for manifest in args.manifest:
        if not manifest.is_file():
            parser.error(f"取得履歴 Parquet が見つかりません: {manifest}")
        resource_ids.update(manifest_resource_ids(manifest))

    rows = coverage(catalog_packages(args.catalog), resource_ids)
    if not rows:
        parser.error("照合する公開ファイルが見つかりません")
    counts = Counter(row["status"] for row in rows)
    summary = {
        "packages": len({row["package"] for row in rows}),
        "files": len(rows),
        "ingested": counts["ingested"],
        "superseded": counts["superseded"],
        "unmatched": counts["unmatched"],
    }
    if args.json:
        print(json.dumps({"summary": summary, "files": rows}, ensure_ascii=False, indent=2))
    else:
        writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        print(" ".join(f"{key}={value}" for key, value in summary.items()), file=sys.stderr)


if __name__ == "__main__":
    main()
