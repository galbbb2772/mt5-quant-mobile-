import tempfile,unittest,threading,json,urllib.request,urllib.error
from pathlib import Path
from http.server import ThreadingHTTPServer
from global_risk import Gate,require_local
from engine import Engine,handler,DEFAULT
from sessions import SLOTS,session_path
class Tests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.d=Path(self.t.name);self.g=Gate(self.d/"risk.json")
        self.e={k:Engine(session_path(self.d/"state.json",k),gate=self.g) for k in SLOTS}
    def tearDown(self):self.t.cleanup()
    def test_startup_locked(self):
        with self.assertRaises(ValueError):self.e["default"].action("start",{})
        with self.assertRaises(ValueError):require_local(self.g.path)
    def test_stop_and_unlock(self):
        self.g.unlock(self.e);require_local(self.g.path)
        for e in self.e.values():e.action("start",{})
        self.e["default"].bar(100,102,99,101);self.e["default"].bar(101,103,100,102)
        self.g.halt(self.e)
        for e in self.e.values():
            self.assertFalse(e.state()["running"]);self.assertIsNone(e.state()["pending"])
        self.assertIsNotNone(self.e["default"].state()["position"])
        self.g.unlock(self.e);self.assertFalse(self.e["slot2"].state()["running"])
        with self.assertRaises(ValueError):self.e["default"].action("start",{})
    def test_restart(self):
        self.g.unlock(self.e);self.assertTrue(Gate(self.g.path).state()["halted"])
    def test_http_e2e(self):
        token="a"*48;h=ThreadingHTTPServer(("127.0.0.1",0),handler(self.e["default"],token,engines=self.e,gate=self.g))
        t=threading.Thread(target=h.serve_forever,daemon=True);t.start()
        def req(op,data=None,slot="default",key=token):
            r=urllib.request.Request("http://127.0.0.1:"+str(h.server_port)+"/api/sessions/"+slot+"/"+op,data=None if data is None else json.dumps(data).encode(),headers={"Authorization":"Bearer "+key})
            with urllib.request.urlopen(r,timeout=3) as res:return json.load(res)
        try:
            self.assertTrue(req("state")["global_risk"]["halted"])
            with self.assertRaises(urllib.error.HTTPError):req("global_unlock",{},key="bad")
            req("global_unlock",{});req("deploy",dict(strategy=DEFAULT,mode="synthetic"),"slot2");req("start",{},"slot2")
            self.assertTrue(req("state",slot="slot2")["running"])
            r=req("global_halt",{});self.assertTrue(r["global_risk"]["halted"]);self.assertFalse(req("state",slot="slot2")["running"])
            with self.assertRaises(urllib.error.HTTPError):req("start",{},"slot2")
        finally:h.shutdown();h.server_close();t.join()
