{# GeoPackage を取得した記録に型を付ける。 #}

select
    file,
    url as source_url,
    sha256,
    bytes,
    media_type,
    cast(retrieved_at as timestamptz) as retrieved_at,
    etag,
    last_modified,
    title,
    description,
    cast(resource_modified as timestamp) as resource_modified
from {{ ref('raw_vegetation_source_file') }}
