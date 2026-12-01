import base64,tempfile,unittest,json,threading,urllib.request,urllib.error
from pathlib import Path
from http.server import ThreadingHTTPServer
from ea_store import Store,sha
from ea_admin import compile_package,install_package
from engine import Engine,handler
def payload(name="test.mq5",data=b"test source"):
    return dict(filename=name,sha256=sha(data),base64=base64.b64encode(data).decode())
class Tests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.d=Path(self.t.name);self.s=Store(self.d/"staged")
    def tearDown(self):self.t.cleanup()
    def test_upload_idempotent(self):
        a=self.s.upload(payload());b=self.s.upload(payload());self.assertEqual(a,b);self.assertEqual(len(self.s.list()),1);self.assertEqual(a["status"],"staged")
    def test_validation(self):
        for p in (payload("../x.mq5"),payload("x.exe"),dict(payload(),sha256="0"*64),dict(payload(),base64="???")):
            with self.assertRaises(ValueError):self.s.upload(p)
    def test_no_overwrite_and_approval(self):
        a=self.s.upload(payload("x.ex5"));root=self.d/"MQL5";(root/"Experts").mkdir(parents=True)
        with self.assertRaises(ValueError):install_package(self.s,a["id"],root)
        m=install_package(self.s,a["id"],root,True);self.assertEqual(m["status"],"installed")
        with self.assertRaises(FileExistsError):install_package(self.s,a["id"],root,True)
    def test_compile_mock(self):
        a=self.s.upload(payload());editor=self.d/"metaeditor64.exe";editor.touch()
        def fake(args,**kwargs):
            self.assertFalse(kwargs["shell"]);d=Path(kwargs["cwd"]);(d/"strategy.log").write_text("Result: 0 errors, 0 warnings");(d/"strategy.ex5").write_bytes(b"mock binary")
        m=compile_package(self.s,a["id"],editor,runner=fake);self.assertEqual(m["status"],"compiled")
    def test_compile_fail_closed(self):
        a=self.s.upload(payload());editor=self.d/"metaeditor64.exe";editor.touch()
        with self.assertRaises(ValueError):compile_package(self.s,a["id"],editor,runner=lambda *a,**k:None)
        self.assertEqual(self.s.metadata(a["id"])["status"],"compile_failed")
    def test_http_upload(self):
        e=Engine(self.d/"state.json");token="a"*48
        h=ThreadingHTTPServer(("127.0.0.1",0),handler(e,token,ea_store=self.s))
        t=threading.Thread(target=h.serve_forever,daemon=True);t.start()
        def req(auth):
            r=urllib.request.Request("http://127.0.0.1:"+str(h.server_port)+"/api/sessions/default/ea_upload",data=json.dumps(payload()).encode(),headers={"Authorization":"Bearer "+auth})
            with urllib.request.urlopen(r,timeout=3) as res:return json.load(res)
        try:
            with self.assertRaises(urllib.error.HTTPError):req("wrong")
            a=req(token);self.assertTrue(a["ea_enabled"]);self.assertEqual(a["ea_packages"][0]["status"],"staged");self.assertFalse(a["running"])
        finally:h.shutdown();h.server_close();t.join()
