"""Private EA staging; no remote execution, compile or install."""
import base64,binascii,hashlib,json,os,re,threading,time
from pathlib import Path
MAX_BYTES=1048576
MAX_FILES=50
MAX_BODY=1500000
ID=re.compile(r"[a-f0-9]{64}")
def sha(b):return hashlib.sha256(b).hexdigest()
def atomic(path,data):
    tmp=path.with_name(path.name+".tmp")
    with tmp.open("wb") as f:
        f.write(data);f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)
class Store:
    def __init__(self,root):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True);self.lock=threading.RLock()
    def folder(self,id):
        if not isinstance(id,str) or not ID.fullmatch(id):raise ValueError("invalid EA id")
        p=self.root/id
        if p.is_symlink():raise ValueError("invalid EA directory")
        return p
    def metadata(self,id):
        p=self.folder(id)
        return json.loads((p/"meta.json").read_text(encoding="utf-8"))
    def update(self,id,m):
        atomic(self.folder(id)/"meta.json",json.dumps(m,ensure_ascii=False,allow_nan=False).encode("utf-8"))
    def list(self):
        with self.lock:
            rows=[]
            for p in sorted(self.root.iterdir()):
                if ID.fullmatch(p.name) and not p.is_symlink() and (p/"meta.json").is_file():
                    try:
                        m=self.metadata(p.name)
                        rows.append({k:m.get(k) for k in ("id","filename","sha256","size","status","created","compiled_sha256","installed_name","message")})
                    except (ValueError,OSError):continue
            return rows[:MAX_FILES]
    def upload(self,p):
        if not isinstance(p,dict) or set(p)!={"filename","sha256","base64"}:raise ValueError("invalid upload fields")
        name,digest,encoded=(p[k] for k in ("filename","sha256","base64"))
        if not isinstance(name,str) or not re.fullmatch(r"[^/\\:\x00-\x1f\x7f]{1,120}\.(?:mq5|ex5)",name,re.I) or name.startswith("."):raise ValueError("only safe MQ5/EX5 filenames accepted")
        if not isinstance(digest,str) or not ID.fullmatch(digest):raise ValueError("invalid SHA256")
        if not isinstance(encoded,str) or len(encoded)>1400000:raise ValueError("file too large")
        try:b=base64.b64decode(encoded,validate=True)
        except (ValueError,binascii.Error):raise ValueError("invalid base64")
        if not 0<len(b)<=MAX_BYTES or sha(b)!=digest:raise ValueError("file length or checksum mismatch")
        ext=Path(name).suffix.lower()
        # A distinct type is a distinct package even if content is identical.
        id=sha(ext.encode("ascii")+b)
        with self.lock:
            d=self.folder(id)
            if (d/"meta.json").exists():
                m=self.metadata(id)
                if sha((d/("source"+ext)).read_bytes())!=digest:raise ValueError("existing file corrupted")
                return m
            if len(self.list())>=MAX_FILES:raise ValueError("EA staging full; administrator cleanup required")
            d.mkdir(exist_ok=True)
            atomic(d/("source"+ext),b)
            m=dict(id=id,filename=name,sha256=digest,size=len(b),status="staged",created=time.time(),message="Awaiting local administrator review; not running")
            self.update(id,m);return m
