"""Persistent fail-closed paper gate. No broker position liquidation."""
import json,threading,time,os
from pathlib import Path
class Gate:
    def __init__(self,path):
        self.path=Path(path);self.lock=threading.RLock()
        self.s=dict(halted=True,reason="startup: explicit unlock required",updated=time.time())
        self.write()
    def write(self):
        self.s["heartbeat"]=time.time()
        self.path.parent.mkdir(parents=True,exist_ok=True)
        temp=self.path.with_name(self.path.name+".tmp")
        with temp.open("w",encoding="utf-8") as f:
            json.dump(self.s,f,allow_nan=False);f.flush();os.fsync(f.fileno())
        os.replace(temp,self.path)
    def heartbeat(self):
        while True:
            time.sleep(2)
            with self.lock:
                try:self.write()
                except Exception:self.s["halted"]=True;self.s["reason"]="risk heartbeat persistence failed"
    def state(self):
        with self.lock:return dict(self.s)
    def require(self):
        if self.s["halted"]:raise ValueError("global paper stop locked; unlock explicitly")
    def halt(self,engines,reason="operator emergency stop"):
        with self.lock:
            self.s=dict(halted=True,reason=reason,updated=time.time())
            errors=[]
            try:self.write()
            except Exception:errors.append("gate persistence failed")
            for key,e in engines.items():
                with e.lock:
                    e.s["running"]=False;e.s["pending"]=None;e.event("Global stop: paper position frozen")
                    try:e.persist()
                    except Exception:errors.append(key+" persistence failed")
            if errors:raise RuntimeError("; ".join(errors))
            return self.state()
    def unlock(self,engines):
        with self.lock:
            if any(e.state()["running"] for e in engines.values()):raise ValueError("all sessions must be paused")
            old=dict(self.s)
            self.s=dict(halted=False,reason="operator unlocked; sessions remain paused",updated=time.time())
            try:self.write()
            except Exception:self.s=old;raise
            return self.state()
def require_local(path):
    # Local demo orders additionally check persisted stop state. Not an atomic broker lock.
    if not path:raise ValueError("global gate path required")
    try:
        d=json.loads(Path(path).read_text(encoding="utf-8"))
        if d.get("halted") is not False or not -2<=time.time()-float(d["heartbeat"])<=10:raise ValueError("halted or stale")
        return d["updated"]
    except Exception:raise ValueError("global stop locked or unavailable; DEMO send blocked")
