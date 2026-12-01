-- 1 行が 1 ポリゴン
select fid, count(*) as n
from {{ ref('polygon') }}
group by all
having count(*) > 1
