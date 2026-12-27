select sensor_id, sum(total_wh) as wh, sum(samples) as measurements
from {{ source('telemetry', 'totals') }} FINAL
group by sensor_id
