import tempfile,unittest,json,time,copy
from pathlib import Path
from engine import Engine
from mt5_bridge import collect,publish
from subscriptions import parse_list,feed_path,resolve,inventory
from test_mt5 import Mock
P=json.loads((Path(__file__).parent/"examples/rule_v2.json").read_text(encoding="utf-8"))
class Tests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.d=Path(self.t.name);self.now=1000
        publish(self.d/"subscriptions.json",[dict(symbol="XAUUSD",timeframe="M5"),dict(symbol="EURUSD",timeframe="M15")])
        a=collect(Mock(),"XAUUSD","M5","TEST",now=self.now);b=copy.deepcopy(a);b["quote"].update(symbol="EURUSD",timeframe="M15",bid=1.1,ask=1.1002)
        publish(feed_path(self.d,"XAUUSD","M5"),a);publish(feed_path(self.d,"EURUSD","M15"),b)
    def tearDown(self):self.t.cleanup()
    def test_parse(self):
        self.assertEqual(parse_list("XAUUSD:M5,EURUSD.m:M15,XAUUSD:M5"),[("XAUUSD","M5"),("EURUSD.m","M15")])
        for v in ("../bad:M5","XAUUSD:M2","",",".join("S"+str(i)+":M5" for i in range(9))):
            with self.assertRaises(ValueError):parse_list(v)
    def test_exact_routing(self):
        a=resolve(self.d,None,P,self.now)
        b=resolve(self.d,None,dict(P,symbol="EURUSD",timeframe="M15"),self.now)
        self.assertEqual(a["quote"]["bid"],100);self.assertEqual(b["quote"]["bid"],1.1)
        self.assertFalse(resolve(self.d,None,dict(P,timeframe="M15"),self.now)["connected"])
    def test_mismatch_no_fallback(self):
        publish(feed_path(self.d,"XAUUSD","M5"),json.loads(feed_path(self.d,"EURUSD","M15").read_text()))
        self.assertFalse(resolve(self.d,feed_path(self.d,"EURUSD","M15"),P,self.now)["connected"])
    def test_failure_isolation(self):
        publish(feed_path(self.d,"XAUUSD","M5"),dict(schema=1,source="mt5_readonly",connected=False,captured_at=self.now,error="test"))
        rows=inventory(self.d,self.now);self.assertFalse(rows[0]["connected"]);self.assertTrue(rows[1]["connected"])
    def test_stale(self):
        self.assertFalse(resolve(self.d,None,P,self.now+21)["connected"])
    def test_engine_routing(self):
        from unittest.mock import patch
        a=Engine(self.d/"a.json",feed_dir=self.d);b=Engine(self.d/"b.json",feed_dir=self.d)
        a.action("deploy",dict(strategy=P,mode="mt5_quote"));b.action("deploy",dict(strategy=dict(P,symbol="EURUSD",timeframe="M15"),mode="mt5_paper"))
        with patch("mt5_snapshot.time.time",return_value=self.now):
            self.assertEqual(a.snapshot()["quote"]["symbol"],"XAUUSD")
            self.assertEqual(b.snapshot()["quote"]["symbol"],"EURUSD")
