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
