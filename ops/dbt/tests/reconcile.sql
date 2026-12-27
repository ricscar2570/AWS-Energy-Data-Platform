select 1 where (select sum(wh) from {{ ref('meters') }}) != 13000
