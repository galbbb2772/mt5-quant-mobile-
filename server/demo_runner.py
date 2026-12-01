"""Locally armed one-roundtrip DEMO V2 acceptance runner, not unrestricted live trading."""
import argparse,json,math,os,secrets,time
from pathlib import Path
from types import SimpleNamespace
from demo_exec import guard,submit,MAGIC
from demo_journal import Journal
from global_risk import require_local
from rules_v2 import validate_v2,signal
from feed import checked
from mt5_bridge import collect,publish
class Runner:
    def __init__(self,mt,j,login,server,p,gate,approve=False):
        self.mt=mt;self.j=j;self.login=login;self.server=server;self.p=validate_v2(p)
        self.gate=gate;self.approve=approve;self.epoch=require_local(gate)
        self.last=None;self.entered=False;self.held=0;self.open_id=None
        self.ended=False
        self.guard()
        self.empty()
    def guard(self):
        if require_local(self.gate)!=self.epoch:raise ValueError("global gate changed; rearm locally")
        guard(self.mt,self.login,self.server)
    def exposures(self):
        positions=self.mt.positions_get();orders=self.mt.orders_get()
        if positions is None or orders is None:raise ValueError("cannot read demo exposures")
        if orders:raise ValueError("unexpected pending orders")
        return positions
    def empty(self):
        if self.exposures():raise ValueError("isolated demo account must start flat")
    def step(self,snap,now=None):
        self.guard()
        if self.ended:return "finished"
        if snap.get("account",{}).get("kind")!="demo" or snap["account"].get("server")!=self.server:raise ValueError("snapshot demo mismatch")
        now=time.time() if now is None else now
        rows,period=checked(SimpleNamespace(s={"strategy":self.p}),snap,now)
        latest=rows[-1][0]
        if not -2<=now-snap["quote"]["tick_time"]<=5:raise ValueError("stale demo quote")
        if self.last is None:self.last=latest;return "warming_up"
        if latest!=self.last and (latest!=self.last+period or not any(t==self.last for t,_ in rows)):raise ValueError("missing closed bar; no replay")
        if self.entered:
            ps=self.exposures()
            if not ps:self.ended=True;return "position absent; verify broker history"
            if len(ps)!=1:raise ValueError("unexpected account exposure")
            pos=ps[0]
            if pos.symbol!=self.p["symbol"] or int(pos.magic)!=MAGIC or str(pos.comment)!="QM"+self.open_id or not 0<float(pos.volume)<=.01:raise ValueError("position ownership uncertain")
            if latest==self.last:return "holding"
            self.last=latest;self.held+=1
            side=1 if pos.type==self.mt.POSITION_TYPE_BUY else -1
            x=self.p["exit"]
            reverse=len(rows)>=x["reverse_bars"] and all((b["c"]-b["o"])*side<0 for _,b in rows[-x["reverse_bars"]:])
            if reverse or self.held>=x["max_bars"]:
                result=submit(self.mt,self.j,self.login,self.server,self.p["symbol"],"sell" if side==1 else "buy",0,secrets.token_hex(8),self.approve,int(pos.ticket),gate_path=self.gate,gate_epoch=self.epoch)
                self.ended=True
                if result["status"]!="confirmed":raise ValueError("close unconfirmed; inspect terminal")
                return "one roundtrip confirmed"
            return "holding"
        if latest==self.last:return "waiting"
        self.last=latest
        self.empty()
        # Require contiguous warmup; no signals from stale/gapped bars.
        tail=[rows[-1]]
        for row in reversed(rows[:-1]):
            if tail[-1][0]-row[0]!=period:break
            tail.append(row)
        sig=signal([b for _,b in reversed(tail)],self.p)
        if not sig:return "waiting"
        points=math.ceil(sig["distance"]/float(snap["quote"]["point"]))
        self.open_id=secrets.token_hex(8)
        result=submit(self.mt,self.j,self.login,self.server,self.p["symbol"],"buy" if sig["side"]==1 else "sell",points,self.open_id,self.approve,gate_path=self.gate,target_r=self.p["exit"]["target_r"],gate_epoch=self.epoch)
        if not self.approve:self.ended=True;return "order checked; no order sent"
        if result["status"]!="confirmed":raise ValueError("entry unconfirmed; inspect terminal")
        self.entered=True
        return "entry confirmed"
def main():
    p=argparse.ArgumentParser(description="One-roundtrip DEMO acceptance only; default check-only")
    p.add_argument("--terminal",required=True);p.add_argument("--login",type=int,required=True);p.add_argument("--server",required=True)
    p.add_argument("--strategy",required=True,help="Reviewed V2 JSON on private VPS")
    p.add_argument("--data",default="data");p.add_argument("--approve-demo-run",action="store_true")
    a=p.parse_args()
    if os.name!="nt":raise SystemExit("Windows DEMO terminal required")
    terminal=Path(a.terminal).resolve()
    if terminal.name.lower() not in ("terminal64.exe","terminal.exe") or not terminal.is_file():raise SystemExit("Invalid terminal executable")
    with Path(a.strategy).open("rb") as fh:raw=fh.read(16385)
    if len(raw)>16384:raise SystemExit("Strategy too large")
    strategy=validate_v2(json.loads(raw));data=Path(a.data);data.mkdir(parents=True,exist_ok=True)
    lock=data/"demo_runner.lock";fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.close(fd)
    path=data/"demo_runner.json"
    def status(s,m=""):
        publish(path,dict(status=s,message=m,symbol=strategy["symbol"],timeframe=strategy["timeframe"],updated=time.time()))
    mt=None
    try:
        import MetaTrader5 as mt
        if not mt.initialize(str(terminal),login=a.login,server=a.server,timeout=10000):raise RuntimeError("initialize failed")
        r=Runner(mt,Journal(data/"demo_orders.sqlite"),a.login,a.server,strategy,data/"global_risk.json",a.approve_demo_run)
        status("armed_demo" if a.approve_demo_run else "check_only")
        while not r.ended:
            snap=collect(mt,strategy["symbol"],strategy["timeframe"],a.server)
            status("running",r.step(snap))
            if not r.ended:time.sleep(1)
        status("finished","One acceptance cycle ended; verify terminal")
    except BaseException as exc:
        status("stopped",str(exc)[:150]);raise
    finally:
        if mt is not None:mt.shutdown()
        lock.unlink(missing_ok=True)
if __name__=="__main__":main()
