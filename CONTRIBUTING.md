# ビルドと更新

データセットの概要は [README.md](README.md) にあります。ここにはこのリポジトリでデータセットをビルド・更新する手順を書きます。

## 開発

```bash
uv sync
uv run python -c "import main; main.download()"   # data/links/ に取得（SYNC_MODE で選んだスキーマ。既定は links）
uv run python tools/generate_models.py             # models/links/ を作り直す（仕様書や列が変わったとき）
uv run dbt build --profiles-dir ci --select links  # 公開せずに手元で作る
scripts/build.sh                                   # Queria に公開する
```

`main.py` は環境変数 `SYNC_MODE`（スキーマ名のカンマ区切り）で選んだスキーマだけを取得して `dbt build --select` します。空なら `links` だけです。選ばなかったスキーマのテーブルは、公開中のバージョンのまま残ります。

```bash
SYNC_MODE=people_flow scripts/build.sh   # 人流（配布物は約 190MB）
SYNC_MODE=cadastral_maps scripts/build.sh         # 登記所備付地図（zip は全国で約 100GB）
SYNC_MODE=cadastral_maps CHIZU_PREFECTURES=13,14 uv run python -c "import main; main.download()"  # 東京都と神奈川県だけ取得
SYNC_MODE=vegetation scripts/build.sh    # 現存植生図2024（GeoPackage は全国で約 8.8GB）
```

- main への push と手動の実行（workflow_dispatch）の Sync は `links` だけを作ります
- `people_flow` の原典は 2021 年 12 月分で公開を終えているので、作り直すのは定義を変えたときだけです。取得した zip は `data/people_flow/raw/` に置いて使い回します
- `cadastral_maps` の原典は年 1 回（春）更新されます。全国の zip は約 100GB あり、GitHub のランナーでは作れないので、手元で作ります
- `vegetation` の原典は不定期に更新されます。更新されたら手元で作り直します
- `people_flow`・`cadastral_maps`・`vegetation` の列やテーブルを変える PR は、マージする前にそのブランチで手元のビルド（`SYNC_MODE=<スキーマ> scripts/build.sh`）を流して公開します。main の Sync は `links` だけを作るので、説明だけが先に main に入ると、カタログに無い列やテーブルの説明で `tabledoc load` が止まり、`links` の更新も止まります

`models/links/` の SQL とテーブルの説明（`<テーブル>.tabledoc.yml`）は `tools/generate_models.py` が作ります。手で直さず、`pipelines/links_tables.py`（テーブルとファイルの対応）か `tools/generate_models.py`（都道府県コードと geometry を付ける列）を直して作り直してください。
