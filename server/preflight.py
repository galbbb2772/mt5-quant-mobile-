"""Local installation checks; never submits orders."""
import argparse,json,os,sys,shutil
from pathlib import Path
from subscriptions import parse_list
def check(subscriptions,terminal=None):
    rows=[]
    def add(name,ok,detail=""):rows.append(dict(name=name,ok=bool(ok),detail=detail))
    add("python",sys.version_info>=(3,12),sys.version.split()[0])
    add("windows",os.name=="nt",os.name)
    try:pairs=parse_list(subscriptions);add("subscriptions",True,str(len(pairs)))
    except ValueError as e:pairs=[];add("subscriptions",False,str(e))
    try:import MetaTrader5 as mt;add("MetaTrader5",True)
    except ImportError:mt=None;add("MetaTrader5",False,"install package in venv")
    if terminal:add("terminal path",Path(terminal).is_file() and Path(terminal).name.lower() in ("terminal64.exe","terminal.exe"))
    add("storage",shutil.disk_usage(Path.cwd()).free>=200*1024**2,"minimum 200 MB free")
    return rows
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--subscriptions",required=True);p.add_argument("--terminal");a=p.parse_args()
    r=check(a.subscriptions,a.terminal);print(json.dumps(r,indent=2));sys.exit(0 if all(x["ok"] for x in r) else 1)
