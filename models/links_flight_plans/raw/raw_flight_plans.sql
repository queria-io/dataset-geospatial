select *
from read_parquet('data/links/flight_plans/*/*.parquet', union_by_name = true, filename = true)
