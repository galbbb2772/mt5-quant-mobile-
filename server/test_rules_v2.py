import copy,json,tempfile,unittest
from pathlib import Path
from engine import Engine,validate
P=json.loads((Path(__file__).parent/"examples/rule_v2.json").read_text(encoding="utf-8"))
class RuleTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.e=Engine(Path(self.t.name)/"state.json")
    def tearDown(self):self.t.cleanup()
    def start(self,change=None):
        p=copy.deepcopy(P);p["entry"].update(range_lookback=2,min_body_ratio=0);p["exit"].update(target_r=1);p["risk"].update(cost_per_unit=.1)
        if change:change(p)
        self.e.action("deploy",dict(strategy=p,mode="synthetic"));self.e.action("start",{})
    def signal(self):
        for o in (100,101,102):self.e.bar(o,o+1.5,o-.5,o+1)
    def test_next_open(self):
        self.start();self.signal();s=self.e.state();self.assertIsNone(s["position"]);self.assertIsNotNone(s["pending"])
        self.e.bar(104,104.5,103.5,104.1);self.assertEqual(self.e.state()["position"]["price"],104)
    def test_stop_priority_and_cost(self):
        self.start();self.signal();self.e.bar(104,107,101,105)
        t=self.e.state()["trades"][-1];self.assertEqual(t["reason"],"paper_stop");self.assertAlmostEqual(t["pnl"],-2.1)
    def test_risk_lock(self):
        self.start(lambda p:p["risk"].update(max_session_loss=1));self.signal();self.e.bar(104,107,101,105)
        self.assertFalse(self.e.state()["running"])
        with self.assertRaises(ValueError):self.e.action("start",{})
    def test_pause_discards_signal(self):
        self.start();self.signal();self.e.action("pause",{});self.assertIsNone(self.e.state()["pending"])
    def test_direction_filter(self):
        self.start(lambda p:p.update(direction="short"));self.signal();self.assertIsNone(self.e.state()["pending"])
    def test_invalid_fields(self):
        p=copy.deepcopy(P);p["entry"]["eval"]="bad"
        with self.assertRaises(ValueError):validate(p)
    def test_relative_scaling(self):
        from rules_v2 import signal
        bars=[dict(o=o,h=o+1.5,l=o-.5,c=o+1) for o in range(100,107)]
        a=signal(bars,P);b=signal([{k:v*10 for k,v in x.items()} for x in bars],P)
        self.assertEqual(a["side"],b["side"]);self.assertAlmostEqual(a["distance"]*10,b["distance"])
