"""Generate bounded batches, measure durable commit times, then reopen and replay."""
import json
import statistics
import tempfile
import time
from pathlib import Path
from scripts.ledger import Ledger


def batch(start):
    for j in range(1000):
        i=start+j
        seq=i//20*19+min(i%20,18)
        yield json.dumps(dict(ts_ms=1704067200000+(seq//10000)*1000,
                              sensor_id=f"m{seq%10000}",wh=10)).encode()


def main():
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"data.sqlite"
        ledger=Ledger(path)
        times=[]
        for start in range(0,200000,1000):
            lines=list(batch(start))
            tick=time.perf_counter()
            ledger.ingest("meter",start,lines)
            times.append(time.perf_counter()-tick)
        ledger.close()
        tick=time.perf_counter()
        ledger=Ledger(path)
        ledger.ingest("meter",199000,list(batch(199000)))
        recovery_ms=(time.perf_counter()-tick)*1000
        result=ledger.report()
        assert result==dict(counts={"accepted":190000,"duplicate":10000},wh=1900000,windows=10000,offsets=200000)
        ledger.close()
        print(json.dumps(dict(**result,batch_size=1000,seconds=sum(times),rows_per_second=int(200000/sum(times)),
                              p95_commit_ms=statistics.quantiles(times,n=100,method="inclusive")[94]*1000,
                              reopen_and_replay_ms=recovery_ms),indent=2))


if __name__=="__main__":
    main()
