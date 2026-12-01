"""Explicit local, tiny-volume DEMO smoke tests only. No network order endpoint.
Use a dedicated Windows demo terminal, never a live or shared terminal.
"""
import argparse,datetime,math,os,re,time
from pathlib import Path
from demo_journal import Journal,ID
from global_risk import require_local
MAGIC=73105213
def guard(mt,login,server):
    a=mt.account_info();t=mt.terminal_info()
    if a is None or t is None or not t.connected:raise ValueError("terminal disconnected")
    if int(a.trade_mode)!=0 or int(a.login)!=login or a.server!=server:raise ValueError("DEMO account identity mismatch; blocked")
    if not a.trade_allowed or not a.trade_expert or not t.trade_allowed or getattr(t,"tradeapi_disabled",True):raise ValueError("terminal/account API trading disabled")
    return a
def number(x):
    x=float(x)
    if not math.isfinite(x):raise ValueError("non-finite value")
    return x
def build(mt,login,server,symbol,side,sl_points,request_id,position_ticket=None,now=None,target_r=0):
    guard(mt,login,server)
    if not ID.fullmatch(request_id) or not re.fullmatch(r"[A-Za-z0-9_.#-]{1,32}",symbol):raise ValueError("invalid id/symbol")
    if side not in ("buy","sell"):raise ValueError("invalid side")
    if not mt.symbol_select(symbol,True):raise ValueError("symbol unavailable")
    i=mt.symbol_info(symbol);q=mt.symbol_info_tick(symbol)
    if i is None or q is None:raise ValueError("symbol or quote unavailable")
    now=time.time() if now is None else now
    if not -2<=now-int(q.time)<=5:raise ValueError("stale quote")
    bid,ask,point=map(number,(q.bid,q.ask,i.point))
    if not 0<bid<=ask or point<=0:raise ValueError("invalid quote")
    if (ask-bid)/point>100+1e-6:raise ValueError("smoke-test spread cap 100 points")
    # Only FOK; no partial-fill fallback or retry.
    if not int(i.filling_mode)&1:raise ValueError("FOK not advertised; unsupported symbol")
    minimum,step,maximum=map(number,(i.volume_min,i.volume_step,i.volume_max))
    positions=mt.positions_get(symbol=symbol);orders=mt.orders_get(symbol=symbol)
    if positions is None or orders is None:raise ValueError("cannot reconcile symbol exposure")
    if orders:raise ValueError("existing pending orders; use isolated demo account")
    entry=ask if side=="buy" else bid
    r=dict(action=mt.TRADE_ACTION_DEAL,symbol=symbol,type=mt.ORDER_TYPE_BUY if side=="buy" else mt.ORDER_TYPE_SELL,price=entry,deviation=10,magic=MAGIC,comment="QM"+request_id,type_filling=mt.ORDER_FILLING_FOK,type_time=mt.ORDER_TIME_GTC)
    if position_ticket is None:
        if positions:raise ValueError("existing symbol positions; no new entry")
        if not 0<minimum<=.01 or not step>0 or minimum>maximum:raise ValueError("minimum lot above demo cap or invalid volume")
        if type(sl_points) is not int or not max(1,int(i.trade_stops_level))<=sl_points<=1000:raise ValueError("SL points outside allowed range")
        r["volume"]=minimum
        sl=round((bid-sl_points*point) if side=="buy" else (ask+sl_points*point),int(i.digits))
        if sl<=0 or (bid-sl if side=="buy" else sl-ask)/point+1e-6<int(i.trade_stops_level):raise ValueError("invalid stop")
        r["sl"]=sl
        if target_r:
            if not 0<number(target_r)<=20:raise ValueError("invalid target R")
            target=round(entry+(entry-sl)*target_r,int(i.digits))
            if target<=0 or (target-ask if side=="buy" else bid-target)/point+1e-6<int(i.trade_stops_level):raise ValueError("invalid target")
            r["tp"]=target
    else:
        matching=[p for p in positions if int(p.ticket)==position_ticket and int(p.magic)==MAGIC and str(p.comment).startswith("QM")]
        if len(positions)!=1 or len(matching)!=1:raise ValueError("owned position not uniquely identified")
        p=matching[0];expected="sell" if p.type==mt.POSITION_TYPE_BUY else "buy"
        if side!=expected or not 0<number(p.volume)<=.01:raise ValueError("wrong closing side or volume")
        r.update(position=position_ticket,volume=float(p.volume))
    guard(mt,login,server)
    return r
def submit(mt,j,login,server,symbol,side,sl_points,id,approve=False,position_ticket=None,now=None,gate_path=None,target_r=0,gate_epoch=None):
    if approve and gate_path is not None:
        if gate_epoch is not None and require_local(gate_path)!=gate_epoch:raise ValueError("gate changed; rearm required")
        require_local(gate_path)
    r=build(mt,login,server,symbol,side,sl_points,id,position_ticket,now,target_r)
    check=mt.order_check(r)
    if check is None or int(check.retcode)!=0:raise ValueError("broker order_check failed")
    if not approve:return dict(status="checked_not_sent",symbol=symbol,volume=r["volume"],side=side)
    data=dict(login=login,server=server,symbol=symbol,side=side,volume=r["volume"],operation="close" if position_ticket else "open",created=time.time(),position=position_ticket)
    j.reserve(id,data)
    try:
        # Last check after durable reservation. Cannot make account check and order_send atomic.
        guard(mt,login,server)
        if gate_path is not None:
            current=require_local(gate_path)
            if gate_epoch is not None and current!=gate_epoch:raise ValueError("gate changed; rearm required")
        result=mt.order_send(r)
        if result is None:raise RuntimeError("no broker response")
        j.update(id,"reported",retcode=int(result.retcode),order=int(result.order),deal=int(result.deal))
    except Exception:
        j.update(id,"unknown");raise
    return reconcile(mt,j,id,login,server)
def reconcile(mt,j,id,login,server):
    guard(mt,login,server);d=j.get(id)
    if d["login"]!=login or d["server"]!=server:raise ValueError("journal account mismatch")
    if d["status"]=="confirmed":return d
    if d.get("order"):
        deals=mt.history_deals_get(ticket=int(d["order"]))
    else:
        start=datetime.datetime.fromtimestamp(d["created"]-60,datetime.timezone.utc)
        end=datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(seconds=60)
        deals=mt.history_deals_get(start,end)
    guard(mt,login,server)
    if deals is None:return d
    matched=[]
    for x in deals:
        if int(x.magic)!=MAGIC or x.symbol!=d["symbol"] or x.type!=(mt.DEAL_TYPE_BUY if d["side"]=="buy" else mt.DEAL_TYPE_SELL):continue
        if d.get("order"):
            if int(x.order)!=int(d["order"]):continue
        elif str(x.comment)!="QM"+id:continue
        if x.entry!=(mt.DEAL_ENTRY_IN if d["operation"]=="open" else mt.DEAL_ENTRY_OUT):continue
        matched.append(x)
    vol=sum(float(x.volume) for x in matched)
    if matched and abs(vol-d["volume"])<1e-8:
        avg=sum(float(x.price)*float(x.volume) for x in matched)/vol
        j.update(id,"confirmed",confirmed_volume=vol,confirmed_price=avg,deal=int(matched[0].ticket))
    # Any uncertain or rejected outcome stays blocked for local review. Never auto retry.
    return j.get(id)
def main():
    p=argparse.ArgumentParser(description="Local DEMO smoke-test only")
    p.add_argument("--terminal",required=True);p.add_argument("--login",type=int,required=True);p.add_argument("--server",required=True)
    p.add_argument("--journal",default="data/demo_orders.sqlite");p.add_argument("--gate",default="data/global_risk.json")
    sub=p.add_subparsers(dest="action",required=True)
    for op in ("open","close"):
        x=sub.add_parser(op);x.add_argument("--id",required=True);x.add_argument("--symbol",required=True);x.add_argument("--side",choices=("buy","sell"),required=True);x.add_argument("--approve-demo-send",action="store_true")
        if op=="open":x.add_argument("--sl-points",type=int,required=True)
        else:x.add_argument("--position",type=int,required=True)
    x=sub.add_parser("reconcile");x.add_argument("--id",required=True)
    a=p.parse_args()
    if os.name!="nt":raise SystemExit("Requires Windows demo terminal")
    terminal=Path(a.terminal).resolve()
    if terminal.name.lower() not in ("terminal64.exe","terminal.exe") or not terminal.is_file():raise SystemExit("Select dedicated local demo terminal executable")
    import MetaTrader5 as mt
    if not mt.initialize(str(terminal),login=a.login,server=a.server,timeout=10000):raise SystemExit("initialize failed; log into dedicated demo terminal first")
    try:
        j=Journal(a.journal)
        if a.action=="reconcile":result=reconcile(mt,j,a.id,a.login,a.server)
        else:result=submit(mt,j,a.login,a.server,a.symbol,a.side,getattr(a,"sl_points",0),a.id,a.approve_demo_send,getattr(a,"position",None),gate_path=a.gate)
        print({k:v for k,v in result.items() if k not in ("login","server")})
    finally:mt.shutdown()
if __name__=="__main__":main()
