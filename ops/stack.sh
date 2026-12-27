#!/usr/bin/env bash
set -euo pipefail
export COMPOSE_PROJECT_NAME="energytest${RANDOM}$$"
curl -fsSL --retry 3 https://repo.maven.apache.org/maven2/org/apache/flink/flink-sql-connector-kafka/3.3.0-1.20/flink-sql-connector-kafka-3.3.0-1.20.jar -o ops/kafka.jar
trap 'rc=$?; if [ "$rc" != 0 ]; then docker compose logs --tail 35; fi; docker compose down -v' EXIT
docker compose up -d
for n in {1..60}; do
  if curl -fsS localhost:8081/overview | grep -Eq '"slots-total" *: *[1-9]' && curl -fsS localhost:8123/ping; then break; fi
  sleep 2
done
for topic in readings totals; do
  docker compose exec -T kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:29092 --create --topic "$topic" --partitions 1 --replication-factor 1
done
docker compose exec -T master /opt/flink/bin/sql-client.sh -f /opt/flink/windows.sql | tee /tmp/energy-sql.log
grep -q 'Job ID' /tmp/energy-sql.log
python -m ops.stack
dbt build --project-dir ops/dbt --profiles-dir ops/dbt
