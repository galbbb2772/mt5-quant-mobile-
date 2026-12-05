"""V1.1 local setup and task entry points. No order execution."""
import argparse,json,os,re,secrets,sys,time
from pathlib import Path
from subscriptions import parse_list
ROOT=Path(__file__).resolve().parent
def configuration(d):
    if not isinstance(d,dict) or set(d)!={"subscriptions","server","terminal"}:raise ValueError("invalid configuration")
    if not all(isinstance(v,str) for v in d.values()):raise ValueError("configuration must be text")
    if not d["subscriptions"] and not d["server"] and not d["terminal"]:return d
    parse_list(d["subscriptions"])
    if not 1<=len(d["server"])<=128 or any(ord(c)<32 for c in d["server"]):raise ValueError("invalid server")
    if d["terminal"] and Path(d["terminal"]).name.lower() not in ("terminal64.exe","terminal.exe"):raise ValueError("invalid terminal")
    return d
def save_config(data,d):
    data=Path(data);data.mkdir(parents=True,exist_ok=True)
    d=configuration(d)
    target=data/"quick_config.json";tmp=target.with_suffix(".tmp")
    tmp.write_text(json.dumps(d,ensure_ascii=False),encoding="utf-8");os.replace(tmp,target)
    token=data/"token.txt"
    if not token.exists():
        with token.open("x",encoding="ascii") as f:f.write(secrets.token_urlsafe(48))
    read_token(token)
def read_token(path):
    t=Path(path).read_text(encoding="utf-8-sig").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,256}",t):raise ValueError("invalid existing token; review locally")
    return t
def env(data):
    data=Path(data)
    return dict(QUANT_TOKEN=read_token(data/"token.txt"),QUANT_BIND="127.0.0.1",QUANT_PORT="8765",QUANT_STATE=str(data/"state.json"),QUANT_MT5_FEED_DIR=str(data/"feeds"),QUANT_GLOBAL_GATE=str(data/"global_risk.json"),QUANT_EA_STAGING=str(data/"ea_staging"),QUANT_DEMO_JOURNAL=str(data/"demo_orders.sqlite"))
def probe(terminal=""):
    import MetaTrader5 as mt
    if not mt.initialize(*([terminal] if terminal else []),timeout=10000):return {"connected":False,"message":"MT5 initialize failed"}
    try:
        a=mt.account_info();t=mt.terminal_info()
        if a is None or t is None or not t.connected:return {"connected":False,"message":"Open MT5 and log in"}
        names=[x.name for x in (mt.symbols_get() or []) if x.visible]
        # Only public instrument names and server; never expose login or credentials.
        choices=[]
        for prefix in ("XAUUSD","EURUSD","USDJPY","US100","USTEC"):
            m=next((x for x in names if x.upper().startswith(prefix)),None)
            if m and m not in choices:choices.append(m)
        return {"connected":True,"server":a.server,"kind":{0:"demo",2:"real"}.get(int(a.trade_mode),"other"),"terminal":str(Path(t.path)/"terminal64.exe"),"suggested":",".join(x+":M5" for x in choices[:4]),"visible":names[:50]}
    finally:mt.shutdown()
def run(role):
    data=ROOT/"data";cfg=configuration(json.loads((data/"quick_config.json").read_text(encoding="utf-8-sig")))
    # Separate task processes. Logs are overwritten at each launch, never contain token.
    with (data/(role+".log")).open("w",encoding="utf-8",buffering=1) as log:
        sys.stdout=sys.stderr=log
        try:
            os.environ.update(env(data))
            if role=="engine":
                if not cfg['subscriptions']:
                    os.environ.pop('QUANT_MT5_FEED_DIR',None)
                    os.environ.pop('QUANT_MT5_SNAPSHOT',None)
                from engine import main
                main()
            else:
                if not cfg["subscriptions"]:return
                from mt5_bridge import main
                sys.argv=["mt5_bridge.py","--subscriptions",cfg["subscriptions"],"--server",cfg["server"],"--feed-dir",str(data/"feeds")]
                if cfg["terminal"]:sys.argv+=["--terminal",cfg["terminal"]]
                main()
        except BaseException:
            import traceback
            traceback.print_exc();raise
def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="action",required=True)
    c=sub.add_parser("configure");c.add_argument("--subscriptions",default="");c.add_argument("--server",default="");c.add_argument("--terminal",default="")
    q=sub.add_parser("probe");q.add_argument("--terminal",default="")
    r=sub.add_parser("run");r.add_argument("role",choices=("engine","bridge"))
    a=p.parse_args()
    if a.action=="configure":save_config(ROOT/"data",dict(subscriptions=a.subscriptions,server=a.server,terminal=a.terminal))
    elif a.action=="probe":print(json.dumps(probe(a.terminal),ensure_ascii=True))
    else:run(a.role)
if __name__=="__main__":main()
