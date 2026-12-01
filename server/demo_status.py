import json,time
from pathlib import Path
def read_status(path):
    if not path:return None
    try:
        with Path(path).open("rb") as f:raw=f.read(8193)
        if len(raw)>8192:return None
        d=json.loads(raw)
        return dict(status=str(d["status"])[:80],symbol=str(d.get("symbol",""))[:32],timeframe=str(d.get("timeframe",""))[:8],message=str(d.get("message",""))[:200],stale=not -2<=time.time()-float(d["updated"])<=15)
    except Exception:return None
