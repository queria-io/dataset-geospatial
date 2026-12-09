{# 現存植生図2024 のポリゴン。1 行が 1 ポリゴン。地図の範囲で引くので、代表点のヒルベルト曲線の順に並べる。 #}

with polygon as (
    select p.* exclude (source_gpkg), st_pointonsurface(p.geometry) as point, f.sha256 as source_sha256
    from {{ ref('stg_polygon') }} p
    join {{ ref('stg_vegetation_source_file') }} f on f.file = p.source_gpkg
)

select * exclude (point, source_sha256), st_x(point) as longitude, st_y(point) as latitude, source_sha256
from polygon
order by st_hilbert(longitude, latitude, {'min_x': 122.0, 'min_y': 20.0, 'max_x': 154.5, 'max_y': 46.0}::box_2d)
