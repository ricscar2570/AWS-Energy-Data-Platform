"""Finite black-box check of a clean local Compose project."""
import json
import time
from urllib.request import Request, urlopen
import paho.mqtt.client as mqtt


def ch(sql):
    req = Request("http://127.0.0.1:8123/?database=energy", data=sql.encode(),
                  headers={"X-ClickHouse-User": "energy", "X-ClickHouse-Key": "local-demo"})
    return urlopen(req, timeout=10).read().decode().strip()


def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect("127.0.0.1")
    client.loop_start()
    try:
        for second in (1, 8, 4, 1, 80, 2):
            payload = dict(sensor_id="meter", timestamp=1704067200+second, energy_consumption=second)
            client.publish("energy/data", json.dumps(payload), qos=1).wait_for_publish(10)
        client.publish("energy/data", "broken", qos=1).wait_for_publish(10)
        for _ in range(90):
            result = ch("SELECT sensor_id,minute_start,total_wh,samples FROM totals FINAL")
            if result:
                assert result == "meter\t2024-01-01 00:00:00\t13000\t3", result
                metrics=urlopen("http://127.0.0.1:9610/metrics",timeout=5).read().decode()
                for kind,n in dict(accepted=4,duplicate=1,late=1,invalid=1).items():
                    assert f'energystream_readings_total{{status="{kind}"}} {n}.0' in metrics, metrics[-800:]
                print("MQTT -> SQLite -> Kafka -> Flink -> Kafka -> ClickHouse PASS",result)
                return
            time.sleep(1)
        raise TimeoutError("no Flink output")
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
