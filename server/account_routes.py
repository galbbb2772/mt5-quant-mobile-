"""Opt-in local read-only four-account routing. No credentials or order execution."""
import hashlib,json,re
from pathlib import Path
from sessions import SLOTS
def fingerprint(server,login):
    if not isinstance(server,str) or not server or len(server)>128 or type(login) is not int or login<=0:
        raise ValueError("invalid local account identity")
    return hashlib.sha256((server.casefold()+":"+str(login)).encode("utf-8")).hexdigest()
def load_routes(path):
    p=Path(path).resolve()
    with p.open("rb") as f: raw=f.read(32769)
    if len(raw)>32768:raise ValueError("route configuration too large")
    obj=json.loads(raw)
    if not isinstance(obj,dict) or set(obj)!=set(SLOTS):raise ValueError("exactly four slot routes required")
    routes={};dirs=set();ids=set();terminals=set()
    for slot in SLOTS:
        x=obj[slot]
        if not isinstance(x,dict) or set(x)!={"label","server","login","terminal","feed_dir","subscriptions"}:raise ValueError("invalid account route fields")
        from subscriptions import parse_list
        parse_list(x["subscriptions"])
        if not isinstance(x["label"],str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}",x["label"]):raise ValueError("invalid route label")
        identity=fingerprint(x["server"],x["login"])
        directory=(p.parent/x["feed_dir"]).resolve()
        terminal=Path(x["terminal"]).resolve()
        if not Path(x["terminal"]).is_absolute() or terminal.name.lower()!="terminal64.exe":raise ValueError("explicit terminal64.exe path required")
        if directory in dirs or identity in ids or terminal in terminals:raise ValueError("account, terminal and feed directory must be distinct")
        if any(directory in d.parents or d in directory.parents for d in dirs):raise ValueError("nested feed directories not allowed")
        dirs.add(directory);ids.add(identity);terminals.add(terminal)
        routes[slot]=dict(label=x["label"],server=x["server"],login=x["login"],terminal=str(terminal),feed_dir=str(directory),subscriptions=x["subscriptions"],identity=identity)
    return routes
