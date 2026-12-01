import copy,json,tempfile,unittest
from pathlib import Path
from engine import Engine
import quote_model as q
P=json.loads((Path(__file__).parent/"examples/rule_v2.json").read_text(encoding="utf-8"))
def snap(last=900,stamp=1499,bid=100.,ask=100.02,cap=None):
    return dict(connected=True,captured_at=stamp if cap is None else cap,quote=dict(symbol="XAUUSD",timeframe="M5",tick_time=int(stamp),tick_time_msc=int(stamp*1000),bid=bid,ask=ask,point=.01),bars=[dict(time=t,open=100,high=102,low=99,close=101) for t in range(last-600,last+1,300)])
class QuoteTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.e=Engine(Path(self.t.name)/"state.json","configured")
        p=copy.deepcopy(P);p["entry"].update(range_lookback=2,min_body_ratio=0);p["exit"].update(target_r=1);p["risk"].update(cost_per_unit=.1)
        self.e.action("deploy",dict(strategy=p,mode="mt5_quote",execution=dict(slippage_points=2,max_spread_points=10)))
        q.start(self.e,snap(),1499);self.e.s["running"]=True
    def tearDown(self):self.t.cleanup()
    def enter(self):
        q.advance(self.e,snap(1200,1500),1500)
        return self.e.state()["position"]
    def test_buy_ask_and_exit_bid(self):
        pos=self.enter();self.assertAlmostEqual(pos["price"],100.04)
        q.advance(self.e,snap(1200,1501,103.1,103.12),1501)
        t=self.e.state()["trades"][0];self.assertEqual(t["reason"],"quote_target");self.assertAlmostEqual(t["exit"],103.08);self.assertAlmostEqual(t["pnl"],2.94)
    def test_duplicate_no_second_fill(self):
        self.enter();self.assertFalse(q.advance(self.e,snap(1200,1500),1500));self.assertEqual(len(self.e.state()["trades"]),0)
    def test_spread_skip(self):
        q.advance(self.e,snap(1200,1500,100,101),1500);self.assertIsNone(self.e.state()["position"])
    def test_stale_and_gap(self):
        with self.assertRaises(ValueError):q.advance(self.e,snap(1200,1500),1511)
        with self.assertRaises(ValueError):q.advance(self.e,snap(1200,1520),1520)
    def test_stop_uses_observed_price(self):
        self.enter();q.advance(self.e,snap(1200,1501,96,96.02),1501);t=self.e.state()["trades"][0]
        self.assertEqual(t["reason"],"quote_stop");self.assertAlmostEqual(t["exit"],95.98)
    def test_short_bid_and_cover_ask(self):
        self.e.s["strategy"]["direction"]="short"
        def down(s):
            for b in s["bars"]:b.update(open=101,close=100)
            return s
        q.start(self.e,down(snap()),1499)
        q.advance(self.e,down(snap(1200,1500)),1500);self.assertAlmostEqual(self.e.s["position"]["price"],99.98)
        q.advance(self.e,down(snap(1200,1501,96.8,96.82)),1501)
        self.assertAlmostEqual(self.e.s["trades"][0]["exit"],96.84)
    def test_flatten_requires_fresh_quote(self):
        self.enter()
        with self.assertRaises(ValueError):q.flatten(self.e,snap(1200,1500),1511)
        self.assertIsNotNone(self.e.s["position"]);q.flatten(self.e,snap(1200,1501),1501);self.assertIsNone(self.e.s["position"])
    def test_invalid_config(self):
        for val in (-1,True,float("nan")):
            with self.assertRaises(ValueError):q.validate_execution(dict(slippage_points=val,max_spread_points=10))
