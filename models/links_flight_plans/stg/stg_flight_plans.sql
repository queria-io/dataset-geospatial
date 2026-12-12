{# 今回取得したファイルに含まれる飛行計画をまとめる #}

select flight.* exclude (filename)
from {{ ref('raw_flight_plans') }} as flight
where flight.filename in (
    select unnest(paths) from {{ ref('raw_flight_plan_source_files') }}
)
