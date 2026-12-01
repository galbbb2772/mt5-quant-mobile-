import json,tempfile,time,unittest
from pathlib import Path
from types import SimpleNamespace as N
from demo_exec import MAGIC
from demo_runner import Runner
from demo_journal import Journal
from global_risk import Gate
from test_demo import Mock
P=json.loads((Path(__file__).parent/"examples/rule_v2.json").read_text(encoding="utf-8"))
def snap(last,now):
    return dict(connected=True,account=dict(kind="demo",server="Demo"),quote=dict(symbol="XAUUSD",timeframe="M5",tick_time=now,point=.01),bars=[dict(time=t,open=100,high=103,low=99,close=102.5) for t in range(last-1500,last+1,300)])
class Tests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.d=Path(self.t.name);self.g=Gate(self.d/"risk.json");self.g.unlock({})
        self.m=Mock();self.j=Journal(self.d/"demo.sqlite")
    def tearDown(self):self.t.cleanup()
    def test_check_only_and_no_replay(self):
        r=Runner(self.m,self.j,123,"Demo",P,self.g.path)
        self.assertEqual(r.step(snap(3900,4200),4200),"warming_up")
        self.assertEqual(r.step(snap(3900,4200),4200),"waiting")
        self.assertEqual(r.step(snap(4200,4500),4500),"order checked; no order sent")
        self.assertTrue(r.ended);self.assertEqual(self.m.sent,0)
    def test_gate_epoch(self):
        r=Runner(self.m,self.j,123,"Demo",P,self.g.path)
        self.g.halt({});self.g.unlock({})
        with self.assertRaises(ValueError):r.step(snap(3900,4200),4200)
        self.assertEqual(self.m.sent,0)
    def test_gap(self):
        r=Runner(self.m,self.j,123,"Demo",P,self.g.path)
        r.step(snap(3900,4200),4200)
        with self.assertRaises(ValueError):r.step(snap(4500,4800),4800)
    def test_real_refusal(self):
        self.m.kind=2
        with self.assertRaises(ValueError):Runner(self.m,self.j,123,"Demo",P,self.g.path,True)
    def test_approved_one_roundtrip_mock(self):
        r=Runner(self.m,self.j,123,"Demo",P,self.g.path,True)
        r.step(snap(3900,4200),4200)
        self.assertEqual(r.step(snap(4200,4500),4500),"entry confirmed")
        self.m.positions=[N(ticket=42,magic=MAGIC,comment="QM"+r.open_id,type=0,volume=.01,symbol="XAUUSD")]
        s=snap(4500,4800)
        s["bars"][-1].update(open=102,close=100)
        self.assertEqual(r.step(s,4800),"one roundtrip confirmed")
        self.assertEqual(self.m.sent,2);self.assertTrue(r.ended)
