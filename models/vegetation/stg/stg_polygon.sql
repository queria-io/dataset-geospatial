{# 植生図のポリゴンの属性を英語の列名にして型を付け、形を GEOMETRY にする。
   植生自然度・作成年度・地域ブロックは数字だけなので整数にする。コードは先頭の 0 を残すため文字列のまま。 #}

select
    fid,
    "植生区分コード" as vegetation_class_code,
    "植生区分" as vegetation_class,
    "大区分コード" as major_code,
    "中区分コード" as middle_code,
    "細区分コード" as minor_code,
    "凡例コード" as legend_code,
    "凡例名" as legend_name,
    cast("植生自然度" as integer) as naturalness,
    "植生自然度区分" as naturalness_class,
    cast("作成年度" as integer) as survey_year,
    cast("地域ブロック" as integer) as region_block,
    st_geomfromwkb(geometry) as geometry,
    -- ポリゴンが載っていた GeoPackage の名前（Parquet の名前は GeoPackage の名前の拡張子を除いたもの）
    regexp_extract(filename, '([^/]+)\.parquet$', 1) || '.gpkg' as source_gpkg
from {{ ref('raw_polygon') }}
