"""Forward-only ingestion of newly observed closed MT5 bars.
Paper fills are OHLC-model estimates calculated after bar close, not executable quotes.
No backfilling trades. A gap or stale snapshot requires manual restart.
"""
import math,time
PERIODS={"M1":60,"M5":300,"M15":900,"H1":3600,"H4":14400}
def checked(engine,snap,now=None):
    now=time.time() if now is None else now
    if not snap.get("connected"):raise ValueError("MT5 snapshot missing or stale")
    p=engine.s["strategy"];q=snap["quote"];period=PERIODS[p["timeframe"]]
    if q["symbol"]!=p["symbol"] or q["timeframe"]!=p["timeframe"]:raise ValueError("MT5 symbol/timeframe mismatch")
    stamp=int(q["tick_time"])
    if not -5<=now-stamp<=60:raise ValueError("MT5 quote stale or market closed")
    rows=[]
    for r in snap["bars"]:
        t=r["time"];o,h,l,c=[r[k] for k in ("open","high","low","close")]
        if type(t) is not int or t<=0 or t+period>stamp or not all(type(v) in (float,int) and math.isfinite(v) and v>0 for v in (o,h,l,c)) or not l<=min(o,c)<=max(o,c)<=h:raise ValueError("invalid or unfinished MT5 bar")
        if rows and t<=rows[-1][0]:raise ValueError("non-monotonic bar timestamps")
        rows.append((t,dict(o=o,h=h,l=l,c=c)))
    if not rows or stamp-(rows[-1][0]+period)>=period:raise ValueError("closed bar feed behind quote")
    return rows,period
def baseline(engine,snap,now=None):
    rows,period=checked(engine,snap,now)
    # Warm up with only the latest contiguous history; do not create old signals.
    tail=[rows[-1]]
    for r in reversed(rows[:-1]):
        if tail[-1][0]-r[0]!=period:break
        tail.append(r)
    engine.s["bars"]=[b for _,b in reversed(tail[:100])]
    engine.s["last_bar_time"]=rows[-1][0]
    engine.s["price"]=rows[-1][1]["c"]
    engine.s["pending"]=None
def advance(engine,snap,now=None):
    rows,period=checked(engine,snap,now)
    last=engine.s.get("last_bar_time")
    latest=rows[-1][0]
    if latest==last:return False
    if last is None or latest!=last+period:raise ValueError("MT5 bar gap; paused without replaying missed bars")
    if not any(t==last for t,_ in rows):raise ValueError("prior MT5 bar missing")
    engine.s["last_bar_time"]=latest
    b=rows[-1][1]
    engine.bar(b["o"],b["h"],b["l"],b["c"])
    return True
