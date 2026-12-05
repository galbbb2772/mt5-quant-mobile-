import tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from mt5_bridge import collect,publish
from mt5_snapshot import read_snapshot
from test_mt5 import Mock
class Current(Mock):
    def symbol_info_tick(self,s):return NS(bid=100,ask=100.02,time=1250)
    def copy_rates_from_pos(self,s,tf,pos,count):
        return [dict(time=1200 if pos==0 else 900,open=99,high=101,low=98,close=100,tick_volume=42)]
class ChartTests(unittest.TestCase):
    def test_current_separate(self):
        d=collect(Current(),"XAUUSD","M5","TEST",now=1250)
        self.assertEqual(d["forming_bar"]["time"],1200)
        self.assertEqual([b["time"] for b in d["bars"]],[900])
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"s.json";publish(p,d);x=read_snapshot(p,1251)
            self.assertEqual(x["forming_bar"]["time"],1200)
            self.assertEqual(len(x["bars"]),1)
            d["forming_bar"]["time"]=900;publish(p,d);x=read_snapshot(p,1251)
            self.assertTrue(x["connected"]);self.assertNotIn("forming_bar",x)
    def test_old_bridge_compatible(self):
        d=collect(Mock(),"XAUUSD","M5","TEST",now=1000)
        self.assertIsNone(d["forming_bar"])
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"s.json";publish(p,d);self.assertTrue(read_snapshot(p,1001)["connected"])
