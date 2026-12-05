import json,os,secrets,socket,subprocess,sys,tempfile,time,unittest,urllib.request,urllib.error
from pathlib import Path
class ProcessSmoke(unittest.TestCase):
    def test_process_restart_and_halt(self):
        with tempfile.TemporaryDirectory() as d:
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
            token=secrets.token_urlsafe(48)
            env=dict(os.environ,QUANT_TOKEN=token,QUANT_BIND='127.0.0.1',QUANT_PORT=str(port),QUANT_STATE=str(Path(d)/'state.json'),QUANT_GLOBAL_GATE=str(Path(d)/'risk.json'),QUANT_TEST_BAR_SECONDS='1')
            for k in ('QUANT_MT5_FEED_DIR','QUANT_MT5_SNAPSHOT','QUANT_EA_STAGING','QUANT_DEMO_JOURNAL'):env.pop(k,None)
            root=Path(__file__).parent
            def req(op,post=False,key=token):
                r=urllib.request.Request('http://127.0.0.1:'+str(port)+'/api/'+op,data=b'{}' if post else None,headers={'Authorization':'Bearer '+key})
                with urllib.request.urlopen(r,timeout=2) as f:return json.load(f)
            for round in range(2):
                p=subprocess.Popen([sys.executable,'-u',str(root/'engine.py')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,cwd=root)
                try:
                    for _ in range(80):
                        try:s=req('state');break
                        except (OSError,urllib.error.URLError):
                            if p.poll() is not None:self.fail('engine exited during startup')
                            time.sleep(.1)
                    else:self.fail('engine not ready')
                    self.assertTrue(s['global_risk']['halted'])
                    self.assertFalse(any(x['running'] for x in s['sessions']))
                    with self.assertRaises(urllib.error.HTTPError):req('state',key='wrong')
                    req('global_unlock',True);req('start',True)
                    if round==1:
                        s=req('global_halt',True);self.assertTrue(s['global_risk']['halted'])
                        self.assertFalse(any(x['running'] for x in s['sessions']))
                finally:p.terminate();p.wait(timeout=10)
