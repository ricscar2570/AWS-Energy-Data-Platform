"""Transactional local stream processor. Offsets refer to an immutable input partition."""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path
from .energy_contract import normalize

WINDOW = 60000
GRACE = 10000


class Ledger:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=30)
        self.db.executescript("""
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=FULL;
        CREATE TABLE IF NOT EXISTS offsets(source TEXT PRIMARY KEY, next INTEGER);
        CREATE TABLE IF NOT EXISTS meters(sensor TEXT PRIMARY KEY, high INTEGER);
        CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,sensor TEXT,ts INTEGER,wh INTEGER,
                                        source TEXT,pos INTEGER);
        CREATE TABLE IF NOT EXISTS windows(sensor TEXT,minute INTEGER,wh INTEGER CHECK(typeof(wh)='integer'),
                                         samples INTEGER,PRIMARY KEY(sensor,minute));
        CREATE TABLE IF NOT EXISTS rejects(source TEXT,pos INTEGER,reason TEXT,digest TEXT,
                                         PRIMARY KEY(source,pos));
        CREATE TABLE IF NOT EXISTS counts(status TEXT PRIMARY KEY,n INTEGER);
        """)

    def close(self):
        self.db.close()

    def position(self, source):
        row = self.db.execute("SELECT next FROM offsets WHERE source=?", (source,)).fetchone()
        return row[0] if row else 0

    def _apply(self, row, source, pos):
        sql = self.db.execute
        uid, sensor, ts, wh = (row[k] for k in ("event_id", "sensor_id", "ts_ms", "wh"))
        previous = sql("SELECT sensor,ts,wh FROM events WHERE id=?", (uid,)).fetchone()
        if previous:
            return "duplicate" if previous == (sensor, ts, wh) else "conflict"
        minute = ts - ts % WINDOW
        high = sql("SELECT high FROM meters WHERE sensor=?", (sensor,)).fetchone()
        if high and minute + WINDOW <= high[0] - GRACE:
            return "late"
        sql("INSERT INTO events VALUES(?,?,?,?,?,?)", (uid, sensor, ts, wh, source, pos))
        sql("INSERT INTO meters VALUES(?,?) ON CONFLICT(sensor) DO UPDATE SET high=max(high,excluded.high)",
            (sensor, ts))
        sql("""INSERT INTO windows VALUES(?,?,?,1) ON CONFLICT(sensor,minute)
               DO UPDATE SET wh=wh+excluded.wh,samples=samples+1""", (sensor, minute, wh))
        return "accepted"

    def ingest(self, source, offset, lines):
        if not source or type(offset) is not int or offset < 0:
            raise ValueError("invalid cursor")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            cursor = self.position(source)
            if offset > cursor:
                raise ValueError("offset gap")
            for pos, line in enumerate(lines, offset):
                if pos < cursor:
                    continue
                try:
                    row = normalize(json.loads(line))
                except (ValueError, RecursionError):
                    status = "invalid"
                else:
                    status = self._apply(row, source, pos)
                if status not in ("accepted", "duplicate"):
                    self.db.execute("INSERT INTO rejects VALUES(?,?,?,?)",
                                    (source, pos, status, hashlib.sha256(line).hexdigest()))
                self.db.execute("INSERT INTO counts VALUES(?,1) ON CONFLICT(status) DO UPDATE SET n=n+1",
                                (status,))
                cursor = pos+1
            self.db.execute("INSERT OR REPLACE INTO offsets VALUES(?,?)", (source, cursor))
        return cursor

    def report(self):
        # One snapshot across all comparisons, including concurrent producers.
        with self.db:
            sql = self.db.execute
            sql("BEGIN")
            counts = dict(sql("SELECT status,n FROM counts"))
            events, wh = sql("SELECT count(*),coalesce(sum(wh),0) FROM events").fetchone()
            windows, n, total = sql("SELECT count(*),coalesce(sum(samples),0),coalesce(sum(wh),0) FROM windows").fetchone()
            rejects = sql("SELECT count(*) FROM rejects").fetchone()[0]
            offsets = sql("SELECT coalesce(sum(next),0) FROM offsets").fetchone()[0]
            if (events != n or total != wh or events != counts.get("accepted", 0)
                    or offsets != sum(counts.values()) or offsets != n + rejects + counts.get("duplicate", 0)):
                raise RuntimeError("reconciliation failed")
            return dict(counts=counts, windows=windows, wh=wh, offsets=offsets)


def run():
    from itertools import batched
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("database")
    p.add_argument("input", type=Path)
    p.add_argument("--source", required=True)
    args = p.parse_args()
    ledger = Ledger(args.database)
    try:
        with args.input.open("rb") as lines:
            offset = 0
            for batch in batched(lines, 1000):
                ledger.ingest(args.source, offset, batch)
                offset += len(batch)
        print(json.dumps(ledger.report()))
    finally:
        ledger.close()


if __name__ == "__main__":
    run()
