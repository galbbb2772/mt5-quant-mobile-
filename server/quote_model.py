"""Sampled MT5 Bid/Ask paper execution; never submits orders."""
import math,time
from feed import checked,baseline
from rules_v2 import signal
DEFAULT_EXEC=dict(slippage_points=0,max_spread_points=0)
def validate_execution(p):
    if not isinstance(p,dict) or set(p)!=set(DEFAULT_EXEC):raise ValueError("invalid execution settings")
    for k in DEFAULT_EXEC:
        if type(p[k]) not in (int,float) or not math.isfinite(p[k]) or not 0<=p[k]<=100000:raise ValueError("invalid "+k)
    return dict(p)
def quote(engine,snap,now=None):
    now=time.time() if now is None else now
    rows,period=checked(engine,snap,now)
    q=snap["quote"];stamp=q.get("tick_time_msc");cap=snap.get("captured_at")
    if type(stamp) is not int or stamp//1000!=q["tick_time"] or not -2<=now-stamp/1000<=10:raise ValueError("quote older than 10 seconds or missing millisecond timestamp")
    if type(cap) not in (int,float) or not math.isfinite(cap) or not -2<=now-cap<=10:raise ValueError("quote snapshot stale")
    bid,ask,point=(q.get(k) for k in ("bid","ask","point"))
    if not all(type(v) in (int,float) and math.isfinite(v) for v in (bid,ask,point)) or not 0<bid<=ask or not point>0:raise ValueError("invalid Bid/Ask")
    return rows,period,dict(time_msc=stamp,captured_at=cap,bid=bid,ask=ask,point=point,spread_points=(ask-bid)/point)
def price(engine,q,side):
    # side is order direction, not position direction.
    d=engine.s["execution"]["slippage_points"]*q["point"]
    v=q["ask"]+d if side==1 else q["bid"]-d
    if not math.isfinite(v) or v<=0:raise ValueError("invalid simulated fill")
    return v
def start(engine,snap,now=None):
    _,_,q=quote(engine,snap,now)
    baseline(engine,snap,now)
    engine.s.update(last_quote=q,price=(q["bid"]+q["ask"])/2)
def close(engine,q,reason):
    pos=engine.s["position"]
    engine.close(price(engine,q,-pos["side"]),reason)
    engine.s["trades"][-1].update(fill_model="sampled_bid_ask",entry_quote=pos.get("entry_quote"),exit_quote=dict(q),slippage_points=engine.s["execution"]["slippage_points"])
    engine.s["cooldown"]=engine.s["strategy"]["risk"]["cooldown_bars"]
def flatten(engine,snap,now=None):
    _,_,q=quote(engine,snap,now)
    engine.s["last_quote"]=q;engine.s["price"]=(q["bid"]+q["ask"])/2
    close(engine,q,"manual_quote_flatten")
def advance(engine,snap,now=None):
    s=engine.s;p=s["strategy"];x=p["exit"]
    rows,period,q=quote(engine,snap,now)
    prev=s.get("last_quote")
    if not prev:raise ValueError("quote baseline missing")
    if q["captured_at"]<prev["captured_at"] or q["captured_at"]-prev["captured_at"]>15:raise ValueError("quote capture gap or clock reversal; paused")
    if q["time_msc"]<prev["time_msc"]:raise ValueError("out-of-order tick; paused")
    last=s["last_bar_time"];latest=rows[-1][0]
    if latest!=last and (latest!=last+period or not any(t==last for t,_ in rows)):raise ValueError("MT5 bar gap; paused without replay")
    if q["time_msc"]==prev["time_msc"]:
        # A fresh collection of an unchanged tick is not a missing collection.
        # Do not trigger trades or write a full state file for duplicate quotes.
        if q["bid"]!=prev["bid"] or q["ask"]!=prev["ask"]:raise ValueError("inconsistent duplicate quote")
        s["last_quote"]=q
        return False
    s["last_quote"]=q;s["price"]=(q["bid"]+q["ask"])/2
    newbar=latest!=last
    if newbar:
        s["bars"]=(s["bars"]+[rows[-1][1]])[-100:]
        s["last_bar_time"]=latest
    pos=s["position"]
    if pos:
        side=pos["side"];mark=q["bid"] if side==1 else q["ask"]
        if newbar:pos["held"]+=1
        reason=None
        if (mark-pos["stop"])*side<=0:reason="quote_stop"
        elif pos["target"] is not None and (mark-pos["target"])*side>=0:reason="quote_target"
        elif newbar and len(s["bars"])>=x["reverse_bars"] and all((b["c"]-b["o"])*side<0 for b in s["bars"][-x["reverse_bars"]:]):reason="quote_reverse"
        elif newbar and pos["held"]>=x["max_bars"]:reason="quote_max_hold"
        if reason:close(engine,q,reason)
    elif newbar and not s.get("risk_locked"):
        if s.get("cooldown",0)>0:s["cooldown"]-=1
        else:
            sig=signal(s["bars"],p)
            if sig:
                cap=s["execution"]["max_spread_points"]
                if cap and q["spread_points"]>cap+1e-9:engine.event("Entry skipped: spread limit")
                else:
                    side=sig["side"];d=sig["distance"];fill=price(engine,q,side)
                    stop=fill-side*d;target=fill+side*d*x["target_r"] if x["target_r"] else None
                    if stop>0 and (target is None or target>0):
                        s["position"]=dict(side=side,price=fill,stop=stop,target=target,units=p["units"],opened=engine.now(),held=0,entry_quote=dict(q))
    engine.persist()
    return True
