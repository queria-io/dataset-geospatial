{{ config(alias='source_file') }}

{# 取り込んだ GeoPackage。1 行が 1 ファイル（地域ブロック、または地域ブロックの前半・後半）。 #}

select
    url,
    'https://www.geospatial.jp/ckan/dataset/biodic_veg2024' as page_url,
    sha256,
    bytes,
    media_type,
    retrieved_at,
    etag,
    last_modified,
    file,
    title,
    description,
    resource_modified
from {{ ref('stg_vegetation_source_file') }}
order by file
