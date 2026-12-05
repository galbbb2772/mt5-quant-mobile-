"""Local Windows pilot for independent MT5 feed bridges. Explicit configs; no broker orders.
Starts only bridges, not the paper engine. Each terminal must already be logged into its DEMO account.
"""
import argparse,os,subprocess,sys,time
from pathlib import Path
from account_routes import load_routes
def main():
    p=argparse.ArgumentParser();p.add_argument("config");p.add_argument("--run",action="store_true")
    a=p.parse_args();routes=load_routes(a.config)
    for slot,r in routes.items():
        if not Path(r["terminal"]).is_file():raise SystemExit(slot+": terminal unavailable")
        print(slot,r["label"],"validated; local feed route",flush=True)
    if not a.run:return
    if os.name!="nt":raise SystemExit("requires Windows")
    children=[]
    try:
        for slot,r in routes.items():
            cmd=[sys.executable,str(Path(__file__).resolve().with_name("mt5_bridge.py")),"--subscriptions",r["subscriptions"],"--server",r["server"],"--terminal",r["terminal"],"--feed-dir",r["feed_dir"],"--expected-login",str(r["login"])]
            children.append(subprocess.Popen(cmd))
        while all(x.poll() is None for x in children):time.sleep(1)
        raise SystemExit("bridge exited; stopping pilot")
    finally:
        for x in children:
            if x.poll() is None:x.terminate()
        for x in children:
            try:x.wait(timeout=5)
            except subprocess.TimeoutExpired:x.kill();x.wait()
if __name__=="__main__":main()
