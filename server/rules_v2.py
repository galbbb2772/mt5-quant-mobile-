"""Versioned declarative paper rules. No eval, imports from user code, or broker orders."""
import copy, math, re
KEYS={"schema","name","symbol","timeframe","units","direction","entry","exit","risk"}
def fields(d,keys):
    if not isinstance(d,dict) or set(d)!=set(keys):raise ValueError("invalid rule fields")
def num(x,lo,hi):
    if type(x) not in (int,float) or not lo<=x<=hi or not math.isfinite(x):raise ValueError("numeric rule out of range")
def integer(x,lo,hi):
    if type(x) is not int or not lo<=x<=hi:raise ValueError("integer rule out of range")
def validate_v2(p):
    fields(p,KEYS)
    if type(p["schema"]) is not int or p["schema"]!=2:raise ValueError("schema must be 2")
    if not isinstance(p["name"],str) or not 0<len(p["name"].strip())<=80:raise ValueError("invalid name")
    if not isinstance(p["symbol"],str) or not re.fullmatch(r"[A-Za-z0-9_.#-]{1,32}",p["symbol"]):raise ValueError("invalid symbol")
    if p["timeframe"] not in ("M1","M5","M15","H1","H4"):raise ValueError("invalid timeframe")
    if p["direction"] not in ("both","long","short"):raise ValueError("invalid direction")
    num(p["units"],0.000001,100)
    e,x,r=p["entry"],p["exit"],p["risk"]
    fields(e,{"streak","range_lookback","min_body_ratio","breakout_lookback"})
    integer(e["streak"],1,5);integer(e["range_lookback"],2,50);num(e["min_body_ratio"],0,5);integer(e["breakout_lookback"],0,50)
    fields(x,{"reverse_bars","stop_range_mult","target_r","max_bars"})
    integer(x["reverse_bars"],1,5);num(x["stop_range_mult"],0.1,10);num(x["target_r"],0,20);integer(x["max_bars"],1,500)
    fields(r,{"cooldown_bars","max_session_loss","cost_per_unit"})
    integer(r["cooldown_bars"],0,100);num(r["max_session_loss"],0.000001,1000000);num(r["cost_per_unit"],0,100)
    return copy.deepcopy(p)
def signal(bars,p):
    e=p["entry"];n=e["streak"];k=e["range_lookback"];b=e["breakout_lookback"]
    # Baseline excludes signal bar. Entry is scheduled for the NEXT bar open.
    if len(bars)<max(n,k+1,b+1):return None
    last=bars[-1];prior=bars[-k-1:-1]
    avg=sum(x["h"]-x["l"] for x in prior)/k
    if avg<=0 or abs(last["c"]-last["o"])/avg<e["min_body_ratio"]:return None
    for side in (1,-1):
        if p["direction"]=="long" and side<0 or p["direction"]=="short" and side>0:continue
        if not all((x["c"]-x["o"])*side>0 for x in bars[-n:]):continue
        if b:
            prev=bars[-b-1:-1]
            if side==1 and last["c"]<=max(x["h"] for x in prev):continue
            if side==-1 and last["c"]>=min(x["l"] for x in prev):continue
        return dict(side=side,distance=avg*p["exit"]["stop_range_mult"])
    return None
def step(engine,o,h,l,c):
    s=engine.s;p=s["strategy"];x=p["exit"];r=p["risk"]
    s.setdefault("pending",None);s.setdefault("cooldown",0);s.setdefault("risk_locked",False)
    pending=s["pending"];s["pending"]=None
    if s["position"] is None and pending and not s["risk_locked"]:
        side=pending["side"];distance=pending["distance"]
        if distance>0 and o-side*distance>0:
            s["position"]=dict(side=side,price=o,stop=o-side*distance,target=o+side*distance*x["target_r"] if x["target_r"] else None,units=p["units"],opened=engine.now(),held=0)
    pos=s["position"];closed=False
    if pos:
        side=pos["side"];stop=pos["stop"];target=pos["target"];pos["held"]+=1
        # If both stop and target occur in a bar, use the adverse stop.
        if (side==1 and l<=stop) or (side==-1 and h>=stop):
            engine.close(min(o,stop) if side==1 else max(o,stop),"paper_stop");closed=True
        elif target is not None and ((side==1 and h>=target) or (side==-1 and l<=target)):
            engine.close(target,"paper_target");closed=True
        elif len(s["bars"])>=x["reverse_bars"] and all((b["c"]-b["o"])*side<0 for b in s["bars"][-x["reverse_bars"]:]):
            engine.close(c,"reverse_close");closed=True
        elif pos["held"]>=x["max_bars"]:
            engine.close(c,"max_hold");closed=True
    if s["realized"]<=-r["max_session_loss"]:
        s["risk_locked"]=True;s["running"]=False;s["pending"]=None;engine.event("Session realized loss limit reached; redeploy required")
    if closed:s["cooldown"]=r["cooldown_bars"];return
    if s["position"] is None and s["running"]:
        if s["cooldown"]>0:s["cooldown"]-=1
        else:s["pending"]=signal(s["bars"],p)
