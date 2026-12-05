"""Windows MT5 read-only snapshot bridge. Never sends or modifies orders."""
import argparse, json, math, os, re, time
from pathlib import Path
from subscriptions import parse_list,feed_path
from account_routes import fingerprint

PERIODS=("M1","M5","M15","H1","H4")
def finite(value):
    x=float(value)
    if not math.isfinite(x):raise ValueError("non-finite terminal value")
    return x

def collect(mt5,symbol,timeframe,expected_server,count=100,now=None):
    now=time.time() if now is None else now
    if not re.fullmatch(r"[A-Za-z0-9_.#-]{1,32}",symbol) or timeframe not in PERIODS or not 1<=count<=200:raise ValueError("invalid instrument/period")
    terminal=mt5.terminal_info();account=mt5.account_info()
    if terminal is None or not terminal.connected or account is None:raise RuntimeError("terminal not connected")
    if expected_server and account.server.casefold()!=expected_server.casefold():raise RuntimeError("unexpected broker server")
    if not mt5.symbol_select(symbol,True):raise RuntimeError("symbol not available")
    info=mt5.symbol_info(symbol);tick=mt5.symbol_info_tick(symbol)
    if info is None or tick is None:raise RuntimeError("quote unavailable")
    bid,ask,point=finite(tick.bid),finite(tick.ask),finite(info.point)
    if not 0<bid<=ask or point<=0:raise RuntimeError("invalid quote")
    stamp=int(tick.time)
    if stamp<=0 or stamp>now+30:raise RuntimeError("invalid tick timestamp")
    rates=mt5.copy_rates_from_pos(symbol,getattr(mt5,"TIMEFRAME_"+timeframe),1,count)
    if rates is None or len(rates)==0:raise RuntimeError("closed bars unavailable")
    bars=[]
    for r in rates:
        o,h,l,c=(finite(r[k]) for k in ("open","high","low","close"))
        if not l<=min(o,c)<=max(o,c)<=h:raise RuntimeError("invalid OHLC")
        bars.append(dict(time=int(r["time"]),open=o,high=h,low=l,close=c,tick_volume=int(r["tick_volume"])))
    bars.sort(key=lambda b:b["time"])
    if any(x["time"]>=y["time"] for x,y in zip(bars,bars[1:])):raise RuntimeError("duplicate bar timestamp")
    # Optional chart-only current bar. Never append it to the execution feed.
    forming=None
    try:
        current=mt5.copy_rates_from_pos(symbol,getattr(mt5,"TIMEFRAME_"+timeframe),0,1)
        if current is not None and len(current)==1:
            r=current[0]; t=int(r["time"])
            o,h,l,c=(finite(r[k]) for k in ("open","high","low","close"))
            period={"M1":60,"M5":300,"M15":900,"H1":3600,"H4":14400}[timeframe]
            if bars[-1]["time"]<t<=stamp<t+period and 0<l<=min(o,c)<=max(o,c)<=h:
                forming=dict(time=t,open=o,high=h,low=l,close=c,tick_volume=int(r["tick_volume"]))
    except Exception:
        pass
    account2=mt5.account_info()
    if account2 is None or account2.login!=account.login or account2.server!=account.server:raise RuntimeError("account changed during read")
    return dict(schema=1,connected=True,captured_at=now,source="mt5_readonly",account=dict(server=account.server,kind={0:"demo",1:"contest",2:"real"}.get(int(account.trade_mode),"unknown"),currency=account.currency,balance=finite(account.balance),equity=finite(account.equity),margin=finite(account.margin),free_margin=finite(account.margin_free),profit=finite(account.profit)),quote=dict(symbol=symbol,timeframe=timeframe,bid=bid,ask=ask,point=point,spread_points=round((ask-bid)/point,3),tick_time=stamp,tick_time_msc=int(getattr(tick,'time_msc',stamp*1000)),tick_age_seconds=max(0,round(now-stamp)),digits=int(info.digits),volume_min=finite(info.volume_min),volume_step=finite(info.volume_step),volume_max=finite(info.volume_max)),bars=bars,forming_bar=forming)

def publish(path,obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".tmp");tmp.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False),encoding="utf-8");os.replace(tmp,path)

def main():
    p=argparse.ArgumentParser(description="MT5 read-only bridge")
    p.add_argument("--symbol");p.add_argument("--subscriptions",help="Comma-separated exact SYMBOL:M5 pairs");p.add_argument("--feed-dir",default="data/feeds");p.add_argument("--timeframe",choices=PERIODS,default="M5")
    p.add_argument("--server",required=True,help="Exact server name displayed in terminal")
    p.add_argument("--expected-login",type=int,default=None,help="Local account pin; not a password")
    p.add_argument("--terminal",default="",help="Optional exact terminal64.exe path")
    p.add_argument("--output",default="data/mt5_snapshot.json")
    args=p.parse_args()
    if bool(args.symbol)==bool(args.subscriptions):p.error("choose --symbol or --subscriptions")
    pairs=parse_list(args.subscriptions) if args.subscriptions else [(args.symbol,args.timeframe)]
    if args.expected_login is not None and args.expected_login<=0:p.error("invalid expected login")
    if os.name!="nt":raise SystemExit("Requires Windows MT5 terminal")
    import MetaTrader5 as mt5
    if args.subscriptions:
        directory=Path(args.feed_dir)
        targets=[(sym,tf,feed_path(directory,sym,tf)) for sym,tf in pairs]
        publish(directory/"subscriptions.json",[dict(symbol=s,timeframe=t) for s,t in pairs])
    else:targets=[(args.symbol,args.timeframe,Path(args.output))]
    def error(path,msg):
        publish(path,dict(schema=1,source="mt5_readonly",connected=False,captured_at=time.time(),error=msg))
    for _,_,path in targets:error(path,"bridge initializing")
    print("Read-only bridge: no broker orders. Close to stop.",flush=True)
    expected_identity=None
    initialized=False
    try:
        while True:
            try:
                if not initialized:
                    initialized=mt5.initialize(*([args.terminal] if args.terminal else []),timeout=10000)
                    if not initialized:raise RuntimeError("initialize failed")
                account=mt5.account_info()
                if account is None:raise RuntimeError("account unavailable")
                identity=(account.login,account.server)
                if expected_identity is None:
                    if account.server.casefold()!=args.server.casefold():raise RuntimeError("unexpected broker server")
                    if args.expected_login is not None and account.login!=args.expected_login:raise RuntimeError("unexpected account identity")
                    expected_identity=identity
                if identity!=expected_identity:raise RuntimeError("account changed; restart bridge explicitly")
                for sym,tf,path in targets:
                    try:
                        before=mt5.account_info()
                        if before is None or (before.login,before.server)!=expected_identity:raise RuntimeError("account changed")
                        obj=collect(mt5,sym,tf,args.server)
                        after=mt5.account_info()
                        if after is None or (after.login,after.server)!=expected_identity:raise RuntimeError("account changed")
                        obj["account_identity"]=fingerprint(after.server,after.login)
                        publish(path,obj)
                    except Exception as exc:
                        error(path,str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__)
                # Feed-specific failures stay isolated; terminal-wide failure is handled above.
            except Exception as exc:
                for _,_,path in targets:error(path,str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__)
                mt5.shutdown();initialized=False
            time.sleep(1)
    finally:
        mt5.shutdown()
        for _,_,path in targets:error(path,"bridge stopped")
if __name__=="__main__":main()
