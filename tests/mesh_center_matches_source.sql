-- メッシュコードから計算した中心が、原典の 1km メッシュ属性の中心（単精度）と 1e-5 度以内で一致する
select m.mesh_code, m.longitude, m.latitude, a.lon_center, a.lat_center
from {{ ref('meshes_1km') }} as m
join read_csv('data/people_flow/attribute_mesh1km_2020.csv', all_varchar = true) as a on a.mesh1kmid = m.mesh_code
where abs(m.longitude - cast(a.lon_center as double)) > 1e-5 or abs(m.latitude - cast(a.lat_center as double)) > 1e-5
