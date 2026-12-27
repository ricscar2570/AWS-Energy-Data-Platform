#!/usr/bin/env bash
set -euo pipefail
export COMPOSE_PROFILES=live
export COMPOSE_PROJECT_NAME="energytest${RANDOM}$$"
bash ops/jar.sh flink/flink-sql-connector-kafka/3.3.0-1.20/flink-sql-connector-kafka-3.3.0-1.20.jar ops/kafka.jar
trap 'rc=$?; if [ "$rc" != 0 ]; then docker compose logs --tail 35; fi; docker compose down -v' EXIT
docker compose up -d kafka mqtt master worker warehouse prometheus grafana
for n in {1..60}; do
  if curl -fsS localhost:8081/overview | grep -Eq '"slots-total" *: *[1-9]' && curl -fsS localhost:8123/ping; then break; fi
  sleep 2
done
for topic in readings totals; do
  docker compose exec -T kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:29092 --create --topic "$topic" --partitions 1 --replication-factor 1
done
docker compose exec -T master /opt/flink/bin/sql-client.sh -f /opt/flink/windows.sql | tee /tmp/energy-sql.log
grep -q 'Job ID' /tmp/energy-sql.log
docker compose up -d --build bridge
curl --retry 30 --retry-connrefused --retry-delay 2 -fsS localhost:9610/metrics >/dev/null
curl -fsS -u admin:local-demo localhost:3000/api/dashboards/uid/energy >/dev/null
python -m ops.stack
sleep 7
for job in energy-warehouse energy-bridge; do
  curl -fsSG --data-urlencode "query=up{job=\"$job\"}" localhost:9090/api/v1/query | python -c 'import json,sys; assert json.load(sys.stdin)["data"]["result"][0]["value"][1]=="1"'
done
echo "Grafana + Prometheus PASS"
dbt build --project-dir ops/dbt --profiles-dir ops/dbt
if [[ "${1:-}" == "--keep" ]]; then
  trap - EXIT
  echo "Stop and remove this demo with docker compose --profile live -p $COMPOSE_PROJECT_NAME down -v"
fi
