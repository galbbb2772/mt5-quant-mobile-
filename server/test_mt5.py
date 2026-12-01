import json,tempfile,unittest
from types import SimpleNamespace as NS
from pathlib import Path
from mt5_bridge import collect,publish
from mt5_snapshot import read_snapshot
class Mock:
    TIMEFRAME_M5=5
    def terminal_info(self):return NS(connected=True)
    def account_info(self):return NS(login=123,server="TEST",trade_mode=0,currency="USD",balance=1000,equity=1001,margin=1,margin_free=1000,profit=1)
    def symbol_select(self,s,enabled):return True
    def symbol_info(self,s):return NS(point=.01,digits=2,volume_min=.01,volume_step=.01,volume_max=100)
    def symbol_info_tick(self,s):return NS(bid=100,ask=100.02,time=999)
    def copy_rates_from_pos(self,s,tf,pos,count):
        assert pos==1
        return [dict(time=900,open=99,high=101,low=98,close=100,tick_volume=42)]
class Tests(unittest.TestCase):
    def test_read(self):
        d=collect(Mock(),"XAUUSD","M5","TEST",now=1000)
        self.assertEqual(d["account"]["kind"],"demo")
        self.assertNotIn("login",d["account"])
        self.assertEqual(d["quote"]["spread_points"],2)
        self.assertEqual(len(d["bars"]),1)
    def test_mismatch(self):
        with self.assertRaises(RuntimeError):collect(Mock(),"XAUUSD","M5","OTHER",now=1000)
    def test_stale_and_whitelist(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"snap.json";d=collect(Mock(),"XAUUSD","M5","TEST",now=1000);d["account"]["login"]=123;publish(p,d)
            self.assertNotIn("login",read_snapshot(p,now=1001)["account"])
            self.assertFalse(read_snapshot(p,now=1021)["connected"])
    def test_missing(self):self.assertFalse(read_snapshot(None)["connected"])
