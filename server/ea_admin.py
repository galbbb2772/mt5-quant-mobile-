"""Local administrator-only MetaEditor compile and Experts installation.
Never attaches to charts, starts EAs, enables AutoTrading or runs uploaded code.
"""
import argparse,os,re,shutil,subprocess,tempfile
from pathlib import Path
from ea_store import Store,sha,MAX_BYTES
def verified_source(store,id):
    d=store.folder(id);m=store.metadata(id)
    ext=Path(m["filename"]).suffix.lower()
    if ext not in (".mq5",".ex5"):raise ValueError("invalid source type")
    p=d/("source"+ext);b=p.read_bytes()
    if len(b)>MAX_BYTES or sha(b)!=m["sha256"]:raise ValueError("source checksum mismatch")
    return d,m,p
def decode_log(b):
    if b.startswith((b"\xff\xfe",b"\xfe\xff")):return b.decode("utf-16",errors="replace")
    if b"\x00" in b[:100]:return b.decode("utf-16-le",errors="replace")
    return b.decode("utf-8-sig",errors="replace")
def compile_package(store,id,editor,include=None,runner=subprocess.run):
    d,m,src=verified_source(store,id)
    if src.suffix!=".mq5":raise ValueError("only MQ5 source needs compilation")
    editor=Path(editor).resolve()
    if editor.name.lower() not in ("metaeditor.exe","metaeditor64.exe") or not editor.is_file():raise ValueError("select local MetaEditor executable")
    m.update(status="compiling",message="Local administrator requested compile");m.pop("compiled_sha256",None);store.update(id,m)
    try:
        with tempfile.TemporaryDirectory(prefix="quant_compile_") as tmp:
            work=Path(tmp);source=work/"strategy.mq5";shutil.copyfile(src,source)
            log=work/"strategy.log";out=work/"strategy.ex5"
            args=[str(editor),"/compile:"+str(source),"/log:"+str(log)]
            if include:
                inc=Path(include).resolve()
                if not inc.is_dir():raise ValueError("invalid include directory")
                args.append("/inc:"+str(inc))
            runner(args,cwd=str(work),timeout=180,check=False,shell=False)
            # MetaEditor exit code alone is not proof of compilation success.
            if not log.is_file() or not out.is_file():raise ValueError("compiler did not produce log and EX5")
            raw=log.read_bytes()[:262144];text=decode_log(raw)
            (d/"compile.log").write_bytes(raw)
            if not re.search(r"\b0\s+errors?\b",text,re.I) or re.search(r"\b[1-9]\d*\s+errors?\b",text,re.I):raise ValueError("compile log not verified as zero errors")
            b=out.read_bytes()
            if not 0<len(b)<=MAX_BYTES*4:raise ValueError("compiled binary size invalid")
            (d/"compiled.ex5").write_bytes(b)
            m.update(status="compiled",compiled_sha256=sha(b),message="Compiled; not installed or running")
    except Exception as exc:
        m.update(status="compile_failed",message=str(exc)[:200]);store.update(id,m);raise
    store.update(id,m);return m
def install_package(store,id,mql5,confirmed=False):
    if not confirmed:raise ValueError("explicit local approval required")
    d,m,src=verified_source(store,id)
    if src.suffix==".mq5":
        if m["status"] not in ("compiled","installed") or not m.get("compiled_sha256"):raise ValueError("compile successfully first")
        src=d/"compiled.ex5";expected=m["compiled_sha256"]
    else:expected=m["sha256"]
    b=src.read_bytes()
    if not b or sha(b)!=expected:raise ValueError("binary checksum mismatch")
    root=Path(mql5).resolve()
    if root.name.lower()!="mql5" or not (root/"Experts").is_dir():raise ValueError("choose actual MT5 MQL5 data directory")
    destdir=root/"Experts"/"QuantMobile"
    if destdir.is_symlink():raise ValueError("symlink destination rejected")
    destdir.mkdir(exist_ok=True)
    if destdir.resolve().parent!=(root/"Experts").resolve():raise ValueError("invalid destination")
    dest=destdir/("QM_"+id+".ex5")
    # No overwrites; existing EAs might be attached to charts.
    with dest.open("xb") as fh:fh.write(b)
    m.update(status="installed",installed_name=dest.name,message="Copied to Experts; not attached, not running; EA type unverified")
    store.update(id,m);return m
def main():
    p=argparse.ArgumentParser(description="Local EA staging administrator; use trusted files only")
    p.add_argument("--root",default="data/ea_staging")
    sub=p.add_subparsers(dest="action",required=True)
    sub.add_parser("list")
    c=sub.add_parser("compile");c.add_argument("id");c.add_argument("--editor",required=True);c.add_argument("--include")
    i=sub.add_parser("install");i.add_argument("id");i.add_argument("--mql5",required=True);i.add_argument("--approve",action="store_true")
    a=p.parse_args();s=Store(a.root)
    if a.action=="list":
        for m in s.list():print(m["id"],m["status"],m["filename"])
        return
    if os.name!="nt":raise SystemExit("Windows MetaTrader installation required")
    if a.action=="compile":
        print(compile_package(s,a.id,a.editor,a.include))
    else:
        if not a.approve:raise SystemExit("Review source and binary before explicit local --approve")
        print(install_package(s,a.id,a.mql5,True))
if __name__=="__main__":main()
