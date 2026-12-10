{# zip を取得した記録に型を付ける。 #}

select
    file,
    url as source_url,
    sha256,
    bytes,
    media_type,
    cast(retrieved_at as timestamptz) as retrieved_at,
    etag,
    last_modified
from {{ ref('raw_people_flow_source_file') }}
