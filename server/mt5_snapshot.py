"""Read optional local MT5 snapshot; fail closed on missing/stale data."""
import json, math, time
from pathlib import Path
def read_snapshot(path,now=None,expected_identity=None):
    if not path:return dict(connected=False,error="MT5 bridge not configured")
    now=time.time() if now is None else now
    try:
        with Path(path).open("rb") as f: raw=f.read(262145)
        if len(raw)>262144:raise ValueError("oversized")
        d=json.loads(raw)
        if d.get("schema")!=1 or d.get("source")!="mt5_readonly":raise ValueError("schema")
        captured=float(d["captured_at"])
        age=now-captured
        if not math.isfinite(age) or age< -5 or age>20:return dict(connected=False,error="MT5 bridge snapshot stale")
        if expected_identity is not None and d.get("account_identity")!=expected_identity:return dict(connected=False,error="MT5 account identity mismatch")
        if d.get("connected") is not True:return dict(connected=False,error=str(d.get("error","MT5 disconnected"))[:150])
        a,q,b=d["account"],d["quote"],d["bars"]
        if not isinstance(a,dict) or not isinstance(q,dict) or not isinstance(b,list) or not 1<=len(b)<=200:raise ValueError("structure")
        # Only return the known whitelist, never account login/name/password.
        account={k:a[k] for k in ("server","kind","currency","balance","equity","margin","free_margin","profit")}
        quote={k:q[k] for k in ("symbol","timeframe","bid","ask","point","spread_points","tick_time","digits","volume_min","volume_step","volume_max")}
        if "tick_time_msc" in q:quote["tick_time_msc"]=q["tick_time_msc"]
        quote["tick_age_seconds"]=max(0,round(now-int(quote["tick_time"])))
        bars=[{k:r[k] for k in ("time","open","high","low","close","tick_volume")} for r in b]
        obj=dict(connected=True,source="mt5_readonly",captured_at=captured,age_seconds=max(0,round(age)),account=account,quote=quote,bars=bars)
        # Validate optional display-only bar independently. Never contaminate closed bars.
        try:
            f=d.get("forming_bar")
            if isinstance(f,dict):
                t=f["time"];o,h,l,c=(f[k] for k in ("open","high","low","close"))
                period={"M1":60,"M5":300,"M15":900,"H1":3600,"H4":14400}[quote["timeframe"]]
                if type(t) is int and bars[-1]["time"]<t<=int(quote["tick_time"])<t+period and all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in (o,h,l,c)) and l<=min(o,c)<=max(o,c)<=h:
                    obj["forming_bar"]={k:f[k] for k in ("time","open","high","low","close","tick_volume")}
                    json.dumps(obj["forming_bar"],allow_nan=False)
        except Exception:
            obj.pop("forming_bar",None)
        json.dumps(obj,allow_nan=False)
        return obj
    except Exception:return dict(connected=False,error="MT5 snapshot unavailable")
