import copy,json,tempfile,time,unittest,threading,urllib.request,urllib.error
from pathlib import Path
from http.server import ThreadingHTTPServer
from engine import Engine,DEFAULT,handler
from feed import baseline,advance
from sessions import SLOTS,session_path
P=json.loads((Path(__file__).parent/"examples/rule_v2.json").read_text(encoding="utf-8"))
def snap(last=900,now=1200,symbol="XAUUSD"):
    return dict(connected=True,quote=dict(symbol=symbol,timeframe="M5",tick_time=now),bars=[dict(time=t,open=100,high=102,low=99,close=101) for t in range(last-600,last+1,300)])
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"state.json"
        self.e=Engine(self.path,"configured")
        self.e.action("deploy",dict(strategy=P,mode="mt5_paper"))
    def tearDown(self):self.tmp.cleanup()
    def test_feed_forward_only(self):
        baseline(self.e,snap(),1200);self.e.s["running"]=True
        self.assertIsNone(self.e.s["pending"])
        self.assertFalse(advance(self.e,snap(),1200))
        self.assertTrue(advance(self.e,snap(1200,1500),1500))
        self.assertFalse(advance(self.e,snap(1200,1500),1500))
        self.assertEqual(self.e.state()["last_bar_time"],1200)
        with self.assertRaises(ValueError):advance(self.e,snap(1800,2100),2100)
    def test_stale_and_wrong_symbol(self):
        with self.assertRaises(ValueError):baseline(self.e,snap(),1300)
        with self.assertRaises(ValueError):baseline(self.e,snap(symbol="EURUSD"),1200)
    def test_restart_no_pending(self):
        baseline(self.e,snap(),1200);self.e.s["running"]=True;self.e.s["pending"]={"side":1,"distance":1};self.e.persist()
        restored=Engine(self.path,"configured")
        self.assertFalse(restored.s["running"]);self.assertIsNone(restored.s["pending"])
    def test_separate_slots(self):
        engines={k:Engine(session_path(self.path,k),"configured") for k in SLOTS}
        a,b=engines["slot2"],engines["slot3"];a.action("start",{})
        self.assertTrue(a.state()["running"]);self.assertFalse(b.state()["running"])
        a.bar(100,102,99,101);a.bar(101,103,100,102)
        self.assertIsNotNone(a.state()["position"]);self.assertIsNone(b.state()["position"])
    def test_http_slot_routing(self):
        engines={k:Engine(session_path(self.path,k),"configured") for k in SLOTS}
        token="a"*48;http=ThreadingHTTPServer(("127.0.0.1",0),handler(engines["default"],token,engines=engines))
        t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
        def req(path,p=None):
            r=urllib.request.Request("http://127.0.0.1:"+str(http.server_port)+path,data=None if p is None else json.dumps(p).encode(),headers={"Authorization":"Bearer "+token})
            with urllib.request.urlopen(r,timeout=3) as res:return json.load(res)
        try:
            a=req("/api/sessions/slot2/start",{});self.assertEqual(a["slot"],"slot2");self.assertTrue(a["running"])
            self.assertFalse(req("/api/state")["running"]);self.assertEqual(len(a["sessions"]),4)
            with self.assertRaises(urllib.error.HTTPError):req("/api/sessions/unknown/start",{})
        finally:http.shutdown();http.server_close();t.join()
