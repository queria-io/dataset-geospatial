select
    prefcode as prefecture_code,
    prefname as prefecture,
    citycode as city_code,
    {{ local_government_code('citycode') }} as local_government_code,
    cityname as city_and_county,
    address
from {{ ref('raw_city_master_2020') }}
