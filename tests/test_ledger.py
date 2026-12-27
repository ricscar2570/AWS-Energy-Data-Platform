import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch
from scripts.ledger import Ledger
from scripts.lambda_function import lambda_handler


def event(t, meter="a", wh=5):
    return json.dumps(dict(ts_ms=t, sensor_id=meter, wh=wh)).encode()


class Reliability(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name)/"energy.sqlite"
        self.store = Ledger(self.path)
        self.addCleanup(self.store.close)

    def test_watermark_conflict_quarantine(self):
        data = [event(69000), event(1999), event(70000), event(2000), event(1,"b"),
                event(1999), event(1999,wh=12), b"broken"]
        self.store.ingest("a",0,data)
        self.assertEqual(self.store.report(), dict(counts=dict(accepted=4,late=1,duplicate=1,
                                                              conflict=1,invalid=1),windows=3,wh=20,offsets=8))
        self.assertEqual(self.store.ingest("a",0,data),8)
        self.assertEqual(self.store.report()["wh"],20)
        with self.assertRaises(ValueError):
            self.store.ingest("a",9,[])
        with self.assertRaises(ValueError):
            self.store.ingest("",0,[])
        self.store.db.execute("UPDATE windows SET wh=0")
        self.store.db.commit()
        with self.assertRaises(RuntimeError):
            self.store.report()

    def test_hard_exit_and_restart(self):
        self.store.ingest("p",0,[event(1)])
        cmd = """import os,sys
from scripts.ledger import Ledger
def fail():
    yield b'{"ts_ms":2,"sensor_id":"a","wh":5}'
    os._exit(37)
Ledger(sys.argv[1]).ingest("p",1,fail())"""
        self.assertEqual(subprocess.run([sys.executable,"-c",cmd,str(self.path)]).returncode,37)
        self.assertEqual(self.store.position("p"),1)
        self.store.ingest("p",1,[event(2)])
        self.assertEqual(self.store.report()["wh"],10)

    def test_cli_and_competing_writers(self):
        def replay(_):
            store = Ledger(self.path)
            try:
                return store.ingest("p",0,[event(i) for i in range(50)])
            finally:
                store.close()
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(list(pool.map(replay,range(8))),[50]*8)
        incoming = self.path.with_suffix(".jsonl")
        incoming.write_bytes(event(50))
        from scripts.ledger import run
        with patch.object(sys,"argv",["ledger",str(self.path),str(incoming),"--source","file"]):
            run()
        self.assertEqual(self.store.report()["wh"],255)

    def test_alerts(self):
        client = Mock()
        sdk = Mock()
        sdk.client.return_value = client
        record = {"kinesis":{"data":base64.b64encode(event(1,wh=400001))}}
        with patch.dict(os.environ,ENERGY_TOPIC_ARN="mock"),patch.dict(sys.modules,{"boto3":sdk}):
            result = lambda_handler({"Records":[record,record,{"body":event(3,wh=400000)}]},None)
        self.assertEqual(result,{"processed":3,"alerts":1})
        client.publish.assert_called_once()

    def test_seeded_generator_is_offline_and_repeatable(self):
        import io
        from contextlib import redirect_stdout
        from scripts.iot_data_simulation import main
        def generate():
            output = io.StringIO()
            with patch.object(sys, "argv", ["generator","--count","21"]), redirect_stdout(output):
                main()
            return output.getvalue().encode().splitlines()
        first = generate()
        self.assertEqual(first, generate())
        self.store.ingest("generator",0,first)
        self.store.ingest("generator",0,first)
        self.assertEqual(self.store.report()["counts"], {"accepted":21})

    def test_generator_publish_clients(self):
        from scripts.iot_data_simulation import main
        import types
        for flag, modules, factory in [
            (["--aws-endpoint","mock.invalid"], ["AWSIoTPythonSDK","AWSIoTPythonSDK.MQTTLib"], "AWSIoTMQTTClient"),
            (["--mqtt"], ["paho","paho.mqtt","paho.mqtt.client"], "Client")]:
            fake = {m: types.ModuleType(m) for m in modules}
            for parent, child in zip(modules,modules[1:]):
                setattr(fake[parent],child.split(".")[-1],fake[child])
            sdk = fake[modules[-1]]
            sdk.CallbackAPIVersion = Mock()
            ctor = Mock()
            setattr(sdk,factory,ctor)
            with patch.dict(sys.modules, fake), patch("time.sleep"), patch.object(sys,"argv",["gen","--count","1"]+flag):
                main()
            ctor.return_value.publish.assert_called_once()
            ctor.return_value.disconnect.assert_called_once()
