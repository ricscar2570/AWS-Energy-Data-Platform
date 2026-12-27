"""Finite local integration test. Use a clean Compose project."""
import json
import queue
import time
from urllib.request import Request, urlopen
from confluent_kafka import Producer, Consumer
import paho.mqtt.client as mqtt
from scripts.energy_contract import normalize


def ch(sql):
    req = Request("http://127.0.0.1:8123/?database=energy", data=sql.encode(),
                  headers={"X-ClickHouse-User": "energy", "X-ClickHouse-Key": "local-demo"})
    return urlopen(req, timeout=10).read().decode().strip()


def main():
    q = queue.Queue(maxsize=256)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_message = lambda c, u, msg: q.put(msg.payload)
    client.connect("127.0.0.1")
    topic = "energy/data"
    client.subscribe(topic, qos=1)
    client.loop_start()
    config = {"bootstrap.servers": "127.0.0.1:9092"}
    producer = Producer({**config, "enable.idempotence": True})
    consumer = Consumer({**config, "group.id": "verify-v1", "auto.offset.reset": "earliest"})
    consumer.subscribe(["totals"])
    try:
        # A later measurement drives the event-time watermark past minute zero.
        sent = set()
        for second in (1, 8, 4, 1, 80):
            payload = dict(sensor_id="meter", timestamp=1704067200+second, energy_consumption=second)
            client.publish(topic, json.dumps(payload), qos=1).wait_for_publish(10)
            row = normalize(json.loads(q.get(timeout=10)))
            if row["event_id"] not in sent:
                producer.produce("readings", key=row["sensor_id"], value=json.dumps(row))
                sent.add(row["event_id"])
        assert producer.flush(20) == 0 and len(sent) == 4
        deadline = time.monotonic()+90
        while time.monotonic() < deadline:
            msg = consumer.poll(1)
            if msg is None:
                continue
            if msg.error():
                raise RuntimeError(msg.error())
            result = json.loads(msg.value())
            assert result["total_wh"] == 13000 and result["samples"] == 3, result
            assert result["sensor_id"] == "meter" and result["minute_start"].startswith("2024-01-01 00:00:00")
            ch("CREATE TABLE totals (sensor_id String, minute_start String, total_wh Int64, samples Int64) ENGINE=MergeTree ORDER BY (sensor_id,minute_start)")
            ch("INSERT INTO totals FORMAT JSONEachRow\n"+json.dumps(result))
            assert ch("SELECT sum(total_wh), sum(samples) FROM totals") == "13000\t3"
            print("MQTT -> Kafka -> Flink -> Kafka -> ClickHouse PASS", result)
            return
        raise TimeoutError("no Flink output")
    finally:
        client.disconnect()
        client.loop_stop()
        consumer.close()


if __name__ == "__main__":
    main()
