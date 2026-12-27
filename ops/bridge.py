"""One local MQTT partition, durable acceptance, Kafka outbox and ClickHouse sink."""
import json
import queue
import threading
from urllib.request import Request, urlopen

from confluent_kafka import Producer, Consumer
import paho.mqtt.client as mqtt
from prometheus_client import Gauge, start_http_server
from scripts.ledger import Ledger


def ch(sql):
    req = Request("http://warehouse:8123/?database=energy", data=sql.encode(),
                  headers={"X-ClickHouse-User": "energy", "X-ClickHouse-Key": "local-demo"})
    return urlopen(req, timeout=10).read()


def run():
    readings = Gauge("energystream_readings_total", "Durable input outcomes", ["status"])
    windows = Gauge("energystream_windows_total", "Completed windows", [])
    ledger = Ledger("/state/ledger.sqlite")
    db = ledger.db
    db.execute("CREATE TABLE IF NOT EXISTS sent(id TEXT PRIMARY KEY)")
    ch("""CREATE TABLE IF NOT EXISTS totals (sensor_id String, minute_start String,
          total_wh Int64, samples Int64) ENGINE=ReplacingMergeTree ORDER BY (sensor_id,minute_start)""")
    config = {"bootstrap.servers": "kafka:29092"}
    producer = Producer({**config, "enable.idempotence": True})
    consumer = Consumer({**config, "group.id": "sink-v1", "enable.auto.commit": False,
                         "auto.offset.reset": "earliest"})
    consumer.subscribe(["totals"])
    q = queue.Queue(maxsize=256)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id="energy-bridge",
                         clean_session=False, manual_ack=True)
    subscribed = threading.Event()
    client.on_subscribe = lambda *args: subscribed.set()
    client.on_connect = lambda c,u,f,r,p: c.subscribe("energy/data",qos=1)
    client.on_message = lambda c,u,msg: q.put(msg)
    client.connect("mqtt")
    client.loop_start()
    if not subscribed.wait(10):
        raise TimeoutError("MQTT subscription not ready")
    start_http_server(9610)
    try:
        while True:
            pending = []
            try:
                pending.append(q.get(timeout=.05))
                while len(pending)<100:
                    pending.append(q.get_nowait())
            except queue.Empty:
                pass
            if pending:
                ledger.ingest("mqtt",ledger.position("mqtt"),[m.payload for m in pending])
                for msg in pending:
                    client.ack(msg.mid,msg.qos)
                for status,n in db.execute("SELECT status,n FROM counts"):
                    readings.labels(status).set(n)
            batch = db.execute("""SELECT id,sensor,ts,wh FROM events WHERE id NOT IN
                                  (SELECT id FROM sent) ORDER BY rowid LIMIT 100""").fetchall()
            errors = []
            for uid,sensor,ts,wh in batch:
                payload = dict(event_id=uid,sensor_id=sensor,ts_ms=ts,wh=wh)
                producer.produce("readings",key=sensor,value=json.dumps(payload),
                                 on_delivery=lambda err,msg: errors.append(err) if err else None)
            if batch:
                if producer.flush(20) or errors:
                    raise RuntimeError("Kafka delivery not confirmed")
                with db:
                    db.executemany("INSERT INTO sent VALUES (?)",[(r[0],) for r in batch])
            for msg in consumer.consume(100,timeout=.05):
                if msg.error():
                    raise RuntimeError(msg.error())
                row = json.loads(msg.value())
                ch("INSERT INTO totals FORMAT JSONEachRow\n"+json.dumps(row))
                consumer.commit(message=msg,asynchronous=False)
                windows.inc()
    finally:
        client.disconnect()
        client.loop_stop()
        consumer.close()
        ledger.close()


if __name__ == "__main__":
    run()
