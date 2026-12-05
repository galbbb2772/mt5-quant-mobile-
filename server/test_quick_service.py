import json,tempfile,unittest
from pathlib import Path
from quick_service import save_config,configuration,env
class QuickTests(unittest.TestCase):
    def test_preserve_token(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            save_config(p,dict(subscriptions="",server="",terminal=""))
            t=env(p)["QUANT_TOKEN"]
            save_config(p,dict(subscriptions="XAUUSD:M5",server="Demo",terminal=""))
            self.assertEqual(t,env(p)["QUANT_TOKEN"])
            self.assertEqual(env(p)["QUANT_BIND"],"127.0.0.1")
            self.assertEqual(json.loads((p/"quick_config.json").read_text())["server"],"Demo")
    def test_invalid(self):
        for p in (dict(subscriptions="XAUUSD:M2",server="Demo",terminal=""),dict(subscriptions="XAUUSD:M5",server="",terminal=""),dict(subscriptions="",server="",terminal="bad.exe")):
            with self.assertRaises(ValueError):configuration(p)
    def test_existing_bad_token(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"token.txt").write_text("bad")
            with self.assertRaises(ValueError):save_config(p,dict(subscriptions="",server="",terminal=""))
    def test_failed_config_preserves_previous(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);save_config(p,dict(subscriptions='',server='',terminal=''))
            before=(p/'quick_config.json').read_bytes();(p/'token.txt').write_text('invalid')
            with self.assertRaises(ValueError):save_config(p,dict(subscriptions='EURUSD:M5',server='Demo',terminal=''))
            self.assertEqual(before,(p/'quick_config.json').read_bytes())
    def test_diagnostic_no_secrets(self):
        from quick_service import diagnostic
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);save_config(p,dict(subscriptions='',server='',terminal=''))
            with patch('quick_service.local_api',return_value=dict(global_risk={'halted':True},strategy={'name':'PRIVATE'},sessions=[dict(slot='default',name='PRIVATE',running=False)],mt5={'account':{'balance':123456}},feeds=[])):
                s=json.dumps(diagnostic(p))
            self.assertNotIn('PRIVATE',s);self.assertNotIn('123456',s);self.assertNotIn((p/'token.txt').read_text(),s)
