-- 植生自然度は 1〜10、98（自然裸地）、99（開放水域）のどれか
select fid, naturalness
from {{ ref('polygons') }}
where naturalness is null or not (naturalness between 1 and 10 or naturalness in (98, 99))
