"""MT5 Quant Mobile v0.6 paper-only execution service. No broker orders."""
import copy, hmac, json, math, os, random, re, threading, time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from mt5_snapshot import read_snapshot
from rules_v2 import validate_v2, step as rule_step

DEFAULT = dict(name="示例：连续K线（非正式策略）", symbol="XAUUSD", timeframe="M5", entry_bars=2, exit_bars=1, units=1)
PERIODS={"M1":60,"M5":300,"M15":900,"H1":3600,"H4":14400}
def utc(): return datetime.now(timezone.utc).isoformat(timespec="seconds")
def validate(p):
    if isinstance(p,dict) and 'schema' in p:return validate_v2(p)
    if not isinstance(p,dict) or set(p)!=set(DEFAULT): raise ValueError("invalid strategy fields")
    if not isinstance(p["name"],str) or not 0<len(p["name"].strip())<=80: raise ValueError("invalid name")
    if not isinstance(p["symbol"],str) or not re.fullmatch(r"[A-Za-z0-9_.#-]{1,32}",p["symbol"]): raise ValueError("invalid symbol")
    if not isinstance(p["timeframe"],str) or p["timeframe"] not in PERIODS: raise ValueError("invalid timeframe")
    for k in ("entry_bars","exit_bars"):
        if type(p[k]) is not int or not 1<=p[k]<=5: raise ValueError("invalid "+k)
    u=p["units"]
    if type(u) not in (int,float) or not math.isfinite(u) or not 0<u<=100: raise ValueError("invalid units")
    return copy.deepcopy(p)
class Engine:
    def __init__(self,path):
        self.path=Path(path); self.lock=threading.RLock(); self.random=random.Random()
        self.s=dict(strategy=copy.deepcopy(DEFAULT),mode="synthetic",running=False,position=None,realized=0.0,trades=[],events=[],updated=utc(),last_error=None,price=None,bars=[],session=1)
        if self.path.exists():
            self.s=json.loads(self.path.read_text(encoding="utf-8"));validate(self.s["strategy"])
            if self.s["mode"]!="synthetic": raise ValueError("unsupported saved mode")
        self.s["running"]=False;self.s["pending"]=None
        self.event("Server started paused; no broker connection")
        self.persist()
    def now(self):return utc()
    def event(self,m):
        self.s["events"].insert(0,dict(time=utc(),message=m));self.s["events"]=self.s["events"][:100]
    def persist(self):
        self.s["updated"]=utc();self.path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_suffix(".tmp");tmp.write_text(json.dumps(self.s,ensure_ascii=False,allow_nan=False),encoding="utf-8");os.replace(tmp,self.path)
    def state(self):
        with self.lock:
            return copy.deepcopy(self.s)
    def action(self,op,p):
        with self.lock:
            old=copy.deepcopy(self.s)
            try:
                if op=="deploy":
                    if set(p)!={"strategy","mode"}: raise ValueError("invalid deployment fields")
                    if self.s["running"] or self.s["position"] is not None: raise ValueError("pause and flatten before deployment")
                    if p.get("mode")!="synthetic": raise ValueError("MT5 real quote adapter not installed; choose synthetic")
                    strategy=validate(p.get("strategy")); self.s.update(strategy=strategy,mode="synthetic",running=False,position=None,realized=0.,trades=[],bars=[],price=None,last_error=None,session=self.s["session"]+1,pending=None,cooldown=0,risk_locked=False)
                    self.event("Synthetic strategy deployed; previous session replaced")
                elif op=="start":
                    if p: raise ValueError("unexpected payload")
                    if self.s.get("risk_locked"):raise ValueError("session loss limit reached; redeploy required")
                    if self.s["position"] is not None: raise ValueError("flatten before restarting; no stale position resume")
                    if not self.s["running"]: self.s["bars"]=[];self.event("Paper simulation started")
                    self.s["running"]=True;self.s["last_error"]=None
                elif op=="pause":
                    if p: raise ValueError("unexpected payload")
                    self.s["running"]=False;self.s["pending"]=None;self.event("Paused; simulated position frozen")
                elif op=="flatten":
                    if p: raise ValueError("unexpected payload")
                    if self.s["running"]: raise ValueError("pause first")
                    if self.s["position"] is not None: self.close(self.s["price"],"manual_flatten")
                    self.event("Paper flatten confirmed")
                else: raise ValueError("unknown action")
                self.persist()
            except Exception:
                self.s=old;raise
            return self.state()
    def close(self,price,reason):
        pos=self.s["position"];cost=self.s["strategy"].get("risk",{}).get("cost_per_unit",0)*pos["units"]
        pnl=round((price-pos["price"])*pos["side"]*pos["units"]-cost,6)
        self.s["trades"].append(dict(time=utc(),entry=pos["price"],exit=price,side=pos["side"],units=pos["units"],pnl=pnl,cost=cost,reason=reason))
        self.s["realized"]=round(self.s["realized"]+pnl,6);self.s["position"]=None
        if self.s["strategy"].get("schema")==2 and self.s["realized"]<=-self.s["strategy"]["risk"]["max_session_loss"]:
            self.s["risk_locked"]=True;self.s["running"]=False;self.s["pending"]=None
        if len(self.s["trades"])>=1000:
            self.s["running"]=False;self.event("Session trade limit reached; paused")
    def bar(self,o,h,l,c):
        with self.lock:
            if not self.s["running"]:return
            if not all(math.isfinite(x) for x in (o,h,l,c)) or not l<=min(o,c)<=max(o,c)<=h:raise ValueError("invalid OHLC")
            p=self.s["strategy"];pos=self.s["position"];bars=self.s["bars"]
            bars.append(dict(o=o,h=h,l=l,c=c));self.s["bars"]=bars[-100:];self.s["price"]=c
            if p.get("schema")==2:
                rule_step(self,o,h,l,c);self.persist();return
            def streak(n,side):
                return len(bars)>=n and all((b["c"]-b["o"])*side>0 for b in bars[-n:])
            if pos is not None:
                side=pos["side"];stop=pos["stop"]
                if (side==1 and l<=stop) or (side==-1 and h>=stop):
                    self.close(min(o,stop) if side==1 else max(o,stop),"paper_stop")
                elif streak(p["exit_bars"],-side): self.close(c,"reverse_close")
            elif len(self.s["trades"])<1000:
                for side in (1,-1):
                    if streak(p["entry_bars"],side):
                        window=bars[-p["entry_bars"]:]
                        stop=min(b["l"] for b in window) if side==1 else max(b["h"] for b in window)
                        if (c-stop)*side>0:self.s["position"]=dict(side=side,price=c,stop=stop,units=p["units"],opened=utc())
                        break
            else:self.s["running"]=False
            self.persist()
    def tick(self):
        with self.lock:
            if not self.s["running"]:return
            o=self.s["price"] if self.s["price"] is not None else 100.
            c=max(.01,o+self.random.gauss(0,.4));h=max(o,c)+self.random.random()*.15;l=max(.001,min(o,c)-self.random.random()*.15)
            self.bar(o,h,l,c)
    def loop(self,interval):
        while True:
            time.sleep(interval)
            try:self.tick()
            except Exception as e:
                with self.lock:
                    self.s["running"]=False;self.s["last_error"]=type(e).__name__;self.event("Engine error: paused")
                    try:self.persist()
                    except Exception:pass
def handler(engine,token,snapshot_path=None):
    def combined(state):
        state['mt5']=read_snapshot(snapshot_path)
        return state
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def reply(self,status,obj):
            b=json.dumps(obj,ensure_ascii=False,allow_nan=False).encode("utf-8")
            self.send_response(status);self.send_header("Content-Type","application/json; charset=utf-8");self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
        def auth(self):
            value=self.headers.get("Authorization","")
            return hmac.compare_digest(value.encode("utf-8"),("Bearer "+token).encode("utf-8"))
        def do_GET(self):
            if self.path=="/healthz":return self.reply(200,{"status":"ok","mode":"paper-only"})
            if not self.auth():return self.reply(401,{"error":"unauthorized"})
            if self.path!="/api/state":return self.reply(404,{"error":"not found"})
            return self.reply(200,combined(engine.state()))
        def do_POST(self):
            if not self.auth():return self.reply(401,{"error":"unauthorized"})
            if self.path not in ("/api/deploy","/api/start","/api/pause","/api/flatten"):return self.reply(404,{"error":"not found"})
            try:
                if self.headers.get("Transfer-Encoding"):raise ValueError("unsupported transfer encoding")
                n=int(self.headers.get("Content-Length","-1"))
                if not 0<n<=16384:raise ValueError("invalid request length")
                p=json.loads(self.rfile.read(n))
                if not isinstance(p,dict):raise ValueError("object required")
                result=engine.action(self.path.rsplit("/",1)[1],p)
            except (ValueError,TypeError,OverflowError) as e:return self.reply(400,{"error":str(e)})
            except Exception:return self.reply(503,{"error":"operation unavailable"})
            return self.reply(200,combined(result))
        def setup(self):
            super().setup();self.connection.settimeout(10)
    return Handler
def main():
    token=os.environ.get("QUANT_TOKEN","")
    if len(token)<32 or not re.fullmatch(r"[A-Za-z0-9_-]+",token):raise SystemExit("QUANT_TOKEN must be 32+ URL-safe characters")
    e=Engine(os.environ.get("QUANT_STATE","data/state.json"))
    interval=float(os.environ.get("QUANT_TEST_BAR_SECONDS","5"))
    if not math.isfinite(interval) or interval<1:raise SystemExit("invalid test bar interval")
    server=ThreadingHTTPServer((os.environ.get("QUANT_BIND","127.0.0.1"),int(os.environ.get("QUANT_PORT","8765"))),handler(e,token,os.environ.get('QUANT_MT5_SNAPSHOT')))
    threading.Thread(target=e.loop,args=(interval,),daemon=True).start()
    print("Paper-only service; synthetic accelerated bars, no broker orders",flush=True);server.serve_forever()
if __name__=="__main__":main()
