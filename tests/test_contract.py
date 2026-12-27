import base64
import json
import unittest
from scripts.energy_contract import normalize, key, decode


class Contract(unittest.TestCase):
    def setUp(self):
        self.row = dict(sensor_id="s", timestamp=1704067200, energy_consumption=4.125)

    def test_equivalent_envelopes(self):
        expected = normalize(self.row)
        self.assertEqual(expected["wh"], 4125)
        for t in (1704067200000, "2024-01-01T01:00:00+01:00", "2024-01-01T00:00:00Z"):
            self.assertEqual(normalize(dict(device_id="s", timestamp=t, value="4.125")), expected)
        self.assertEqual(normalize(expected), expected)
        self.assertNotEqual(key(expected), key(normalize(dict(self.row, timestamp=1704067201))))
        raw = json.dumps(self.row)
        for env in (self.row, {"body": raw}, {"kinesis": {"data": base64.b64encode(raw.encode())}}):
            self.assertEqual(normalize(decode(env)), expected)

    def test_reject(self):
        for change in (dict(schema="v2"), dict(timestamp=None), dict(sensor_id="/"),
                       dict(timestamp="2025-02-29T00:00:00Z"), dict(timestamp="2024-01-01T00:00:00"),
                       dict(value=3), dict(wh=2), dict(energy_consumption="-1"), dict(device_id="a"),
                       dict(event_id=""), dict(energy_consumption=0.0001), dict(ts_ms=0),
                       dict(timestamp=1e20), dict(timestamp=-1), dict(energy_consumption="NaN"),
                       dict(ts_ms=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                normalize(dict(self.row, **change))
