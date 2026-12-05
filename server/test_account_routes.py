import json,tempfile,unittest
from pathlib import Path
from account_routes import load_routes,fingerprint
from sessions import SLOTS
from subscriptions import feed_path,resolve
from mt5_bridge import collect,publish
from test_mt5 import Mock
from engine import Engine
class Routes(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.d=Path(self.t.name);self.p=self.d/"routes.json"
        self.r={s:dict(label=s,server="TEST",login=100+i,terminal=str(self.d/s/"terminal64.exe"),feed_dir=s+"/feeds",subscriptions="XAUUSD:M5") for i,s in enumerate(SLOTS)}
    def tearDown(self):self.t.cleanup()
    def load(self):
        self.p.write_text(json.dumps(self.r));return load_routes(self.p)
    def test_distinct(self):
        r=self.load();self.assertEqual(len({v["identity"] for v in r.values()}),4)
        self.r["slot2"]["login"]=self.r["default"]["login"]
        with self.assertRaises(ValueError):self.load()
    def test_wrong_feed_identity(self):
        r=self.load()["default"];d=Path(r["feed_dir"])
        publish(d/"subscriptions.json",[dict(symbol="XAUUSD",timeframe="M5")])
        snap=collect(Mock(),"XAUUSD","M5","TEST",now=1000);snap["account_identity"]=r["identity"]
        publish(feed_path(d,"XAUUSD","M5"),snap)
        p=dict(symbol="XAUUSD",timeframe="M5")
        x=resolve(d,None,p,1001,r["identity"]);self.assertTrue(x["connected"]);self.assertNotIn("account_identity",x)
        self.assertFalse(resolve(d,None,p,1001,fingerprint("TEST",999))["connected"])
        snap.pop("account_identity");publish(feed_path(d,"XAUUSD","M5"),snap)
        self.assertFalse(resolve(d,None,p,1001,r["identity"])["connected"])
    def test_state_pin(self):
        r=self.load();p=self.d/"state.json"
        Engine(p,account_route=r["default"])
        with self.assertRaises(ValueError):Engine(p,account_route=r["slot2"])
        with self.assertRaises(ValueError):Engine(p)
