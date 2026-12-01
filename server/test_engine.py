import json, tempfile, threading, unittest, urllib.request, urllib.error
from pathlib import Path
from http.server import ThreadingHTTPServer
from engine import Engine, DEFAULT, handler, validate
class Test(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"state.json";self.e=Engine(self.path)
    def tearDown(self):self.tmp.cleanup()
    def test_validation(self):
        for bad in (True,0,101,float("nan"),"1"):
            with self.assertRaises(ValueError):validate(dict(DEFAULT,units=bad))
    def test_lifecycle(self):
        self.e.action("deploy",dict(strategy=DEFAULT,mode="synthetic"));self.e.action("start",{})
        self.e.bar(100,102,99,101);self.e.bar(101,103,100,102)
        self.assertEqual(self.e.state()["position"]["side"],1)
        with self.assertRaises(ValueError):self.e.action("deploy",dict(strategy=DEFAULT,mode="synthetic"))
        self.e.action("pause",{});self.e.action("flatten",{})
        self.assertEqual(len(self.e.state()["trades"]),1);self.assertIsNone(self.e.state()["position"])
    def test_stop(self):
        self.e.action("start",{});self.e.bar(100,102,99,101);self.e.bar(101,103,100,102)
        self.e.bar(98,99,97,98)
        self.assertEqual(self.e.state()["realized"],-4)
    def test_restart_paused(self):
        self.e.action("start",{});self.assertFalse(Engine(self.path).state()["running"])
    def test_no_mt5(self):
        with self.assertRaises(ValueError):self.e.action("deploy",dict(strategy=DEFAULT,mode="mt5_paper"))
        self.assertEqual(self.e.state()["mode"],"synthetic")
    def test_http(self):
        token="a"*48;http=ThreadingHTTPServer(("127.0.0.1",0),handler(self.e,token));t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
        url="http://127.0.0.1:"+str(http.server_port)
        def req(path,p=None,auth=True):
            r=urllib.request.Request(url+path,data=None if p is None else json.dumps(p).encode(),headers={"Authorization":"Bearer "+token} if auth else {})
            with urllib.request.urlopen(r,timeout=3) as response:return json.load(response)
        try:
            with self.assertRaises(urllib.error.HTTPError) as cm:req("/api/state",auth=False)
            self.assertEqual(cm.exception.code,401)
            self.assertFalse(req("/api/state")["running"])
            self.assertTrue(req("/api/start",{})["running"])
            self.assertFalse(req("/api/pause",{})["running"])
            self.assertIsNone(req("/api/flatten",{})["position"])
        finally:http.shutdown();http.server_close();t.join()
if __name__=="__main__":unittest.main()
