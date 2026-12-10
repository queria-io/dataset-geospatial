{# 筆に団体コードを付け、形を GEOMETRY にする。
   原典の形には自己交差するものが 0.3% ほどあるので st_makevalid を通す。 #}

select
    city_code,
    {{ local_government_code('city_code') }} as local_government_code,
    city_name as city_and_county,
    oaza_code as larger_section_town_code,
    chome_code,
    koaza_code as small_administrative_unit_code,
    yobi_code as spare_code,
    oaza as larger_section_town,
    chome,
    koaza as small_administrative_unit,
    yobi as spare,
    chiban as land_number,
    crs as coordinate_system,
    datum,
    accuracy,
    coord_type as coordinate_type,
    undetermined_members,
    st_makevalid(st_geomfromwkb(geometry)) as geometry,
    st_makevalid(st_geomfromwkb(local_geometry)) as local_geometry,
    lng as longitude,
    lat as latitude,
    map_name,
    file,
    fude_id as parcel_id,
    -- 筆が載っていた zip の名前（Parquet の名前は zip の名前の拡張子を除いたもの）
    regexp_extract(filename, '([^/]+)\.parquet$', 1) || '.zip' as source_zip
from {{ ref('raw_parcel') }}
