"""EnergyStream v1. One sample per sensor per millisecond unless an explicit ID is supplied."""
import base64
import hashlib
import json
import re
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
TOKEN = re.compile(r"[A-Za-z0-9._:-]{1,128}")


def decode(record):
    if "kinesis" in record:
        return json.loads(base64.b64decode(record["kinesis"]["data"], validate=True))
    body = record.get("body", record)
    return json.loads(body) if isinstance(body, (str, bytes)) else body


def instant(value, legacy=False):
    if isinstance(value, str) and "T" in value:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            if not legacy:
                raise ValueError("timezone")
            dt = dt.replace(tzinfo=timezone.utc)
        ms = (dt - EPOCH) // timedelta(milliseconds=1)
    else:
        n = Decimal(str(value))
        if not n.is_finite() or not 0 <= n < 4102444800000:
            raise ValueError("timestamp")
        ms = int(n if n >= 100000000000 else n * 1000)
    if not 0 <= ms < 4102444800000:
        raise ValueError("timestamp")
    return ms


def normalize(data):
    if not isinstance(data, dict) or data.get("schema", "energy.v1") != "energy.v1":
        raise ValueError("schema")
    sensor = data.get("sensor_id", data.get("device_id"))
    if not isinstance(sensor, str) or not TOKEN.fullmatch(sensor):
        raise ValueError("sensor")
    if data.get("device_id", sensor) != sensor:
        raise ValueError("conflicting sensor")
    try:
        if "ts_ms" in data:
            ms = data["ts_ms"]
            if type(ms) is not int or not 0 <= ms < 4102444800000:
                raise ValueError("ts_ms")
            if "timestamp" in data and instant(data["timestamp"], "device_id" in data) != ms:
                raise ValueError("conflicting dates")
        else:
            ms = instant(data.get("timestamp"), "device_id" in data)
        amounts = []
        for field in ("energy_consumption", "value", "wh"):
            if field in data:
                n = Decimal(str(data[field]))
                if not n.is_finite() or not 0 <= n <= 10**12 or len(n.as_tuple().digits) > 24:
                    raise ValueError("range")
                if field != "wh":
                    n *= 1000
                if n != int(n):
                    raise ValueError("sub-Wh")
                amounts.append(int(n))
    except (InvalidOperation, OverflowError) as exc:
        raise ValueError("number") from exc
    if len(set(amounts)) != 1 or amounts[0] > 10**12:
        raise ValueError("energy")
    uid = data.get("event_id", hashlib.sha256(f"{sensor}/{ms}".encode()).hexdigest())
    if not isinstance(uid, str) or not TOKEN.fullmatch(uid):
        raise ValueError("id")
    return dict(schema="energy.v1", sensor_id=sensor, ts_ms=ms, wh=amounts[0], event_id=uid)


def key(row):
    return "raw-data/" + hashlib.sha256(row["event_id"].encode()).hexdigest() + ".json"
