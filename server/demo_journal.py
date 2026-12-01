"""Durable demo execution intent journal. No secrets or account login in phone view."""
import sqlite3,json,time,re
from pathlib import Path
from contextlib import contextmanager,closing
ID=re.compile(r"[a-f0-9]{16}")
class Journal:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db() as c:c.execute("CREATE TABLE IF NOT EXISTS intents (id TEXT PRIMARY KEY, status TEXT NOT NULL, data TEXT NOT NULL, updated REAL NOT NULL)")
    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path,timeout=5)) as c:
            c.execute("PRAGMA synchronous=FULL")
            with c:yield c
    def reserve(self,id,data):
        if not ID.fullmatch(id):raise ValueError("invalid request id")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT 1 FROM intents WHERE id=?",(id,)).fetchone():raise ValueError("duplicate request id; never resend")
            if c.execute("SELECT 1 FROM intents WHERE status IN ('pending','unknown','reported')").fetchone():raise ValueError("unresolved prior request; reconcile first")
            c.execute("INSERT INTO intents VALUES (?,?,?,?)",(id,"pending",json.dumps(data,allow_nan=False),time.time()))
    def get(self,id):
        with self.db() as c:r=c.execute("SELECT status,data FROM intents WHERE id=?",(id,)).fetchone()
        if not r:raise ValueError("request id not found")
        return dict(json.loads(r[1]),status=r[0],id=id)
    def update(self,id,status,**fields):
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT data FROM intents WHERE id=?",(id,)).fetchone()
            if not row:raise ValueError("request not found")
            d=json.loads(row[0]);d.update(fields)
            c.execute("UPDATE intents SET status=?,data=?,updated=? WHERE id=?",(status,json.dumps(d,allow_nan=False),time.time(),id))
def view(path):
    if not path or not Path(path).is_file():return []
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True,timeout=1)) as c:
            rows=c.execute("SELECT id,status,data,updated FROM intents ORDER BY updated DESC LIMIT 30").fetchall()
        result=[]
        for id,status,raw,updated in rows:
            d=json.loads(raw)
            result.append(dict(id=id,status=status,updated=updated,**{k:d.get(k) for k in ("symbol","side","volume","operation","retcode","order","deal","confirmed_volume","confirmed_price")}))
        return result
    except Exception:return []
