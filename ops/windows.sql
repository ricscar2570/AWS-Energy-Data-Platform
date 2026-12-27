SET 'execution.checkpointing.interval' = '5 s';
SET 'table.local-time-zone' = 'UTC';
CREATE TABLE readings (
  sensor_id STRING, ts_ms BIGINT, wh BIGINT, event_id STRING,
  observed AS TO_TIMESTAMP_LTZ(ts_ms,3),
  WATERMARK FOR observed AS observed - INTERVAL '10' SECOND
) WITH (
  'connector'='kafka','topic'='readings','properties.bootstrap.servers'='kafka:29092',
  'properties.group.id'='windows-v1','scan.startup.mode'='earliest-offset','format'='json'
);
CREATE TABLE totals (
  sensor_id STRING, minute_start TIMESTAMP(3), total_wh BIGINT, samples BIGINT
) WITH (
  'connector'='kafka','topic'='totals','properties.bootstrap.servers'='kafka:29092','format'='json'
);
INSERT INTO totals
SELECT sensor_id, window_start, SUM(wh), COUNT(*)
FROM TABLE(TUMBLE(TABLE readings, DESCRIPTOR(observed), INTERVAL '1' MINUTE))
GROUP BY sensor_id,window_start,window_end;
