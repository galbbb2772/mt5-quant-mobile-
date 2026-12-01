import tempfile,time,unittest
from types import SimpleNamespace as N
from pathlib import Path
from demo_exec import submit,reconcile,MAGIC
from demo_journal import Journal,view
ID="a"*16
class Mock:
    TRADE_ACTION_DEAL=1;ORDER_TYPE_BUY=0;ORDER_TYPE_SELL=1;ORDER_FILLING_FOK=0;ORDER_TIME_GTC=0;POSITION_TYPE_BUY=0
    DEAL_TYPE_BUY=0;DEAL_TYPE_SELL=1;DEAL_ENTRY_IN=0;DEAL_ENTRY_OUT=1
    def __init__(self):self.kind=0;self.sent=0;self.positions=[];self.result=True;self.check=0;self.deals=[];self.switch=False
    def account_info(self):return N(login=123,server="Demo",trade_mode=self.kind,trade_allowed=True,trade_expert=True)
    def terminal_info(self):return N(connected=True,trade_allowed=True,tradeapi_disabled=False)
    def symbol_select(self,*a):return True
    def symbol_info(self,*a):return N(point=.01,digits=2,filling_mode=1,volume_min=.01,volume_step=.01,volume_max=1,trade_stops_level=10)
    def symbol_info_tick(self,*a):return N(time=int(time.time()),bid=100,ask=100.02)
    def positions_get(self,**kw):return self.positions
    def orders_get(self,**kw):return []
    def order_check(self,r):
        if self.switch:self.kind=2
        return N(retcode=self.check)
    def order_send(self,r):
        self.sent+=1
        if not self.result:return None
        self.deals=[N(magic=MAGIC,symbol=r["symbol"],type=r["type"],order=7,comment=r["comment"],entry=1 if "position" in r else 0,volume=r["volume"],price=r["price"],ticket=8)]
        return N(retcode=10009,order=7,deal=8)
    def history_deals_get(self,*a,**k):return self.deals
class Tests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.p=Path(self.t.name)/"journal.sqlite";self.j=Journal(self.p);self.m=Mock()
    def tearDown(self):self.t.cleanup()
    def send(self,id=ID,approve=True,**kw):return submit(self.m,self.j,123,"Demo","XAUUSD",kw.pop("side","buy"),20,id,approve,**kw)
    def test_check_only(self):self.assertEqual(self.send(approve=False)["status"],"checked_not_sent");self.assertEqual(self.m.sent,0)
    def test_real_blocked(self):
        self.m.kind=2
        with self.assertRaises(ValueError):self.send()
        self.assertEqual(self.m.sent,0)
    def test_switch_after_check(self):
        self.m.switch=True
        with self.assertRaises(ValueError):self.send()
        self.assertEqual(self.m.sent,0)
    def test_confirm_duplicate(self):
        self.assertEqual(self.send()["status"],"confirmed")
        with self.assertRaises(ValueError):self.send()
        self.assertEqual(self.m.sent,1);self.assertNotIn("login",view(self.p)[0])
    def test_unknown_blocks_new(self):
        self.m.result=False
        with self.assertRaises(RuntimeError):self.send()
        with self.assertRaises(ValueError):self.send("b"*16)
        self.assertEqual(self.m.sent,1)
    def test_check_rejected(self):
        self.m.check=10019
        with self.assertRaises(ValueError):self.send()
        self.assertEqual(self.m.sent,0)
    def test_owned_close(self):
        self.m.positions=[N(ticket=42,magic=MAGIC,comment="QM"+ID,type=0,volume=.01)]
        self.assertEqual(self.send(side="sell",position_ticket=42)["status"],"confirmed")
    def test_foreign_position(self):
        self.m.positions=[N(ticket=42,magic=0,comment="manual",type=0,volume=.01)]
        with self.assertRaises(ValueError):self.send(side="sell",position_ticket=42)
        self.assertEqual(self.m.sent,0)
