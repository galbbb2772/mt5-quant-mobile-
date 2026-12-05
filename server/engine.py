"""MT5 Quant Mobile v0.6 paper-only execution service. No broker orders."""
import copy, hmac, json, math, os, random, re, threading, time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from contextlib import nullcontext
from global_risk import Gate
from demo_status import read_status
from mt5_snapshot import read_snapshot
from rules_v2 import validate_v2, step as rule_step
from feed import baseline, advance
from sessions import SLOTS, session_path
from account_routes import load_routes
import quote_model
from subscriptions import resolve, inventory
from ea_store import Store, MAX_BODY
from demo_journal import view as demo_view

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
    def __init__(self,path,snapshot_path=None,feed_dir=None,gate=None,account_route=None):
        self.path=Path(path); self.snapshot_path=snapshot_path; self.feed_dir=feed_dir; self.gate=gate; self.account_route=account_route; self.lock=threading.RLock(); self.random=random.Random()
        self.s=dict(strategy=copy.deepcopy(DEFAULT),mode="synthetic",running=False,position=None,realized=0.0,trades=[],events=[],updated=utc(),last_error=None,price=None,bars=[],session=1)
        if self.path.exists():
            self.s=json.loads(self.path.read_text(encoding="utf-8"));validate(self.s["strategy"])
            if self.s["mode"] not in ("synthetic","mt5_paper","mt5_quote"): raise ValueError("unsupported saved mode")
        if account_route:
            if self.s.get("account_route_identity",account_route["identity"])!=account_route["identity"]:raise ValueError("saved state account route mismatch")
            self.s["account_route_identity"]=account_route["identity"]
        elif "account_route_identity" in self.s:raise ValueError("isolated account state requires route config")
        self.s["running"]=False;self.s["pending"]=None
        self.event("Server started paused; no broker connection")
        self.persist()
    def snapshot(self,strategy=None):return resolve(self.feed_dir,self.snapshot_path,strategy or self.s['strategy'],expected_identity=self.account_route['identity'] if self.account_route else None)
    def now(self):return utc()
    def event(self,m):
        self.s["events"].insert(0,dict(time=utc(),message=m));self.s["events"]=self.s["events"][:100]
    def persist(self):
        self.s["updated"]=utc();self.path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_suffix(".tmp");tmp.write_text(json.dumps(self.s,ensure_ascii=False,allow_nan=False),encoding="utf-8");os.replace(tmp,self.path)
    def state(self):
        with self.lock:
            return copy.deepcopy(self.s)
    def summary(self,slot):
        with self.lock:
            v=self.s;p=v['strategy']
            return dict(slot=slot,name=p['name'],symbol=p['symbol'],timeframe=p['timeframe'],mode=v['mode'],running=v['running'],has_position=v['position'] is not None,risk_locked=v.get('risk_locked',False))
    def action(self,op,p):
        with (self.gate.lock if self.gate else nullcontext()), self.lock:
            if self.gate and op in ("start","deploy"):self.gate.require()
            old=copy.deepcopy(self.s)
            try:
                if op=="deploy":
                    if set(p) not in ({"strategy","mode"},{"strategy","mode","execution"}): raise ValueError("invalid deployment fields")
                    if self.s["running"] or self.s["position"] is not None: raise ValueError("pause and flatten before deployment")
                    mode=p.get("mode");strategy=validate(p.get("strategy"))
                    if mode not in ("synthetic","mt5_paper","mt5_quote"):raise ValueError("unsupported paper mode")
                    if mode in ("mt5_paper","mt5_quote") and (not (self.snapshot_path or self.feed_dir) or strategy.get("schema")!=2):raise ValueError("MT5 paper mode requires configured bridge and V2 strategy")
                    if mode!="mt5_quote" and "execution" in p:raise ValueError("execution settings only for quote mode")
                    execution=quote_model.validate_execution(p.get("execution",quote_model.DEFAULT_EXEC))
                    self.s.update(strategy=strategy,mode=mode,running=False,position=None,realized=0.,trades=[],bars=[],price=None,last_error=None,session=self.s["session"]+1,pending=None,cooldown=0,risk_locked=False,last_bar_time=None,last_quote=None,execution=execution)
                    self.event("Paper strategy deployed; previous session replaced")
                elif op=="start":
                    if p: raise ValueError("unexpected payload")
                    if self.s["running"]:return self.state()
                    if self.s.get("risk_locked") or len(self.s["trades"])>=1000:raise ValueError("session limit reached; redeploy required")
                    if self.s["position"] is not None: raise ValueError("flatten before restarting; no stale position resume")
                    self.s["bars"]=[];self.s["pending"]=None
                    if self.s["mode"]=="mt5_paper":baseline(self,self.snapshot())
                    elif self.s["mode"]=="mt5_quote":quote_model.start(self,self.snapshot())
                    self.event("Paper simulation started")
                    self.s["running"]=True;self.s["last_error"]=None
                elif op=="pause":
                    if p: raise ValueError("unexpected payload")
                    self.s["running"]=False;self.s["pending"]=None;self.event("Paused; simulated position frozen")
                elif op=="flatten":
                    if p: raise ValueError("unexpected payload")
                    if self.s["running"]: raise ValueError("pause first")
                    if self.s["position"] is not None:
                        if self.s["mode"]=="mt5_quote":quote_model.flatten(self,self.snapshot())
                        else:self.close(self.s["price"],"manual_flatten")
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
        with (self.gate.lock if self.gate else nullcontext()), self.lock:
            if self.gate and self.gate.s["halted"]:
                if self.s["running"]:
                    self.s["running"]=False;self.s["pending"]=None;self.persist()
                return
            if not self.s["running"]:return
            if self.s["mode"]=="mt5_paper":
                advance(self,self.snapshot());return
            if self.s["mode"]=="mt5_quote":
                quote_model.advance(self,self.snapshot());return
            o=self.s["price"] if self.s["price"] is not None else 100.
            c=max(.01,o+self.random.gauss(0,.4));h=max(o,c)+self.random.random()*.15;l=max(.001,min(o,c)-self.random.random()*.15)
            self.bar(o,h,l,c)
    def loop(self,interval):
        while True:
            time.sleep(1 if self.s["mode"]=="mt5_quote" else interval)
            try:self.tick()
            except Exception as e:
                with self.lock:
                    self.s["running"]=False;self.s["pending"]=None;self.s["last_error"]=str(e)[:160] if isinstance(e,ValueError) else type(e).__name__;self.event("Engine error: paused")
                    try:self.persist()
                    except Exception:pass
def handler(engine,token,snapshot_path=None,engines=None,ea_store=None,demo_path=None,gate=None):
    engines=engines or {"default":engine}
    def combined(state,slot):
        instance=engines[slot]
        state["mt5"]=instance.snapshot(state['strategy']) if instance.account_route else resolve(instance.feed_dir,snapshot_path or instance.snapshot_path,state['strategy'])
        state['feeds']=inventory(instance.feed_dir,expected_identity=instance.account_route['identity'] if instance.account_route else None)
        state['account_route']=instance.account_route['label'] if instance.account_route else None
        state.pop('account_route_identity',None)
        state["slot"]=slot
        state["api_version"]="1.0-rc1"
        state["global_risk"]=gate.state() if gate else None
        state["demo_runner"]=read_status(Path(demo_path).parent/"demo_runner.json" if demo_path else None)
        state["demo_journal_configured"]=bool(demo_path)
        state["demo_orders"]=demo_view(demo_path)
        state["ea_enabled"]=ea_store is not None
        state["ea_packages"]=ea_store.list() if ea_store else []
        state["sessions"]=[e.summary(k) for k,e in engines.items()]
        return state
    def route(path):
        m=re.fullmatch(r"/api/(?:(?:sessions/([a-z0-9]+)/))?(state|deploy|start|pause|flatten|ea_upload|global_halt|global_unlock)",path)
        if not m or (m.group(1) or "default") not in engines:return None,None
        return m.group(1) or "default",m.group(2)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def reply(self,status,obj):
            b=json.dumps(obj,ensure_ascii=False,allow_nan=False).encode("utf-8")
            self.send_response(status);self.send_header("Content-Type","application/json; charset=utf-8");self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
        def auth(self):
            value=self.headers.get("Authorization","")
            return hmac.compare_digest(value.encode("utf-8"),("Bearer "+token).encode("utf-8"))
        def do_GET(self):
            if self.path=="/healthz":return self.reply(200,{"status":"ok","mode":"paper-only","api_version":"1.0-rc1"})
            if not self.auth():return self.reply(401,{"error":"unauthorized"})
            slot,op=route(self.path)
            if op!="state":return self.reply(404,{"error":"not found"})
            return self.reply(200,combined(engines[slot].state(),slot))
        def do_POST(self):
            if not self.auth():return self.reply(401,{"error":"unauthorized"})
            slot,op=route(self.path)
            if op not in ("deploy","start","pause","flatten","ea_upload","global_halt","global_unlock"):return self.reply(404,{"error":"not found"})
            try:
                if self.headers.get("Transfer-Encoding"):raise ValueError("unsupported transfer encoding")
                n=int(self.headers.get("Content-Length","-1"))
                if not 0<n<=(MAX_BODY if op=="ea_upload" else 16384):raise ValueError("invalid request length")
                p=json.loads(self.rfile.read(n))
                if not isinstance(p,dict):raise ValueError("object required")
                if op in ("global_halt","global_unlock"):
                    if gate is None or p:raise ValueError("global gate unavailable or invalid payload")
                    if op=="global_halt":gate.halt(engines)
                    else:gate.unlock(engines)
                    result=engines[slot].state()
                elif op=="ea_upload":
                    if ea_store is None:raise ValueError("EA staging disabled on this server")
                    ea_store.upload(p);result=engines[slot].state()
                else:result=engines[slot].action(op,p)
            except (ValueError,TypeError,OverflowError) as e:return self.reply(400,{"error":str(e)})
            except Exception:return self.reply(503,{"error":"operation unavailable"})
            return self.reply(200,combined(result,slot))
        def setup(self):
            super().setup();self.connection.settimeout(10)
    return Handler
def main():
    token=os.environ.get("QUANT_TOKEN","")
    if len(token)<32 or not re.fullmatch(r"[A-Za-z0-9_-]+",token):raise SystemExit("QUANT_TOKEN must be 32+ URL-safe characters")
    state_path=os.environ.get("QUANT_STATE","data/state.json");snapshot_path=os.environ.get("QUANT_MT5_SNAPSHOT");feed_dir=os.environ.get("QUANT_MT5_FEED_DIR")
    gate=Gate(os.environ.get("QUANT_GLOBAL_GATE",str(Path(state_path).parent/"global_risk.json")))
    route_path=os.environ.get("QUANT_ACCOUNT_ROUTES")
    routes=load_routes(route_path) if route_path else None
    if routes:
        if snapshot_path:raise SystemExit("legacy snapshot incompatible with isolated account routes")
        # Pilot uses separate state root. Refuse to reinterpret existing positions or records.
        if any(session_path(state_path,slot).exists() for slot in SLOTS):
            for slot in SLOTS:
                p=session_path(state_path,slot)
                if p.exists():
                    saved=json.loads(p.read_text(encoding="utf-8"))
                    if saved.get("account_route_identity")!=routes[slot]["identity"]:raise SystemExit("state belongs to a different route; use a fresh state root")
        engines={slot:Engine(session_path(state_path,slot),None,routes[slot]["feed_dir"],gate,routes[slot]) for slot in SLOTS}
    else:engines={slot:Engine(session_path(state_path,slot),snapshot_path,feed_dir,gate) for slot in SLOTS}
    e=engines["default"]
    interval=float(os.environ.get("QUANT_TEST_BAR_SECONDS","5"))
    if not math.isfinite(interval) or interval<1:raise SystemExit("invalid test bar interval")
    server=ThreadingHTTPServer((os.environ.get("QUANT_BIND","127.0.0.1"),int(os.environ.get("QUANT_PORT","8765"))),handler(e,token,snapshot_path,engines,Store(os.environ["QUANT_EA_STAGING"]) if os.environ.get("QUANT_EA_STAGING") else None,os.environ.get("QUANT_DEMO_JOURNAL"),gate))
    threading.Thread(target=gate.heartbeat,daemon=True).start()
    for instance in engines.values():threading.Thread(target=instance.loop,args=(interval,),daemon=True).start()
    print("Paper-only service; independent sessions; synthetic or delayed MT5 bar model; no broker orders",flush=True);server.serve_forever()
if __name__=="__main__":main()
