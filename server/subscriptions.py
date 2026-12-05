"""Bounded, exact symbol/timeframe routing, independent snapshot files."""
import hashlib,json,re,time
from pathlib import Path
from mt5_snapshot import read_snapshot
PERIODS=("M1","M5","M15","H1","H4")
MAX_FEEDS=8
def validate_pair(symbol,period):
    if not isinstance(symbol,str) or not re.fullmatch(r"[A-Za-z0-9_.#-]{1,32}",symbol) or period not in PERIODS:raise ValueError("invalid subscription symbol or timeframe")
    return symbol,period
def parse_list(value):
    pairs=[]
    for item in value.split(","):
        parts=item.strip().split(":")
        if len(parts)!=2:raise ValueError("use SYMBOL:M5,SYMBOL:M15")
        pair=validate_pair(*parts)
        if pair not in pairs:pairs.append(pair)
    if not 1<=len(pairs)<=MAX_FEEDS:raise ValueError("configure 1 to 8 subscriptions")
    return pairs
def feed_path(directory,symbol,period):
    symbol,period=validate_pair(symbol,period)
    digest=hashlib.sha256((symbol+":"+period).encode("ascii")).hexdigest()
    return Path(directory)/("feed_"+digest+".json")
def manifest(directory):
    if not directory:return []
    try:
        with (Path(directory)/"subscriptions.json").open("rb") as fh:raw=fh.read(8193)
        if len(raw)>8192:raise ValueError("oversized")
        data=json.loads(raw)
        if not isinstance(data,list) or not 1<=len(data)<=MAX_FEEDS:raise ValueError("invalid manifest")
        pairs=[validate_pair(x["symbol"],x["timeframe"]) for x in data]
        if len(set(pairs))!=len(pairs):raise ValueError("duplicates")
        return pairs
    except Exception:return []
def resolve(directory,legacy,strategy,now=None,expected_identity=None):
    try:
        pair=validate_pair(strategy["symbol"],strategy["timeframe"])
        if directory:
            if pair not in manifest(directory):return dict(connected=False,error="MT5 subscription not configured")
            snap=read_snapshot(feed_path(directory,*pair),now,expected_identity)
        else:snap=read_snapshot(legacy,now,expected_identity)
        if snap.get("connected") and (snap["quote"]["symbol"],snap["quote"]["timeframe"])!=pair:
            return dict(connected=False,error="MT5 subscription mismatch")
        return snap
    except Exception:return dict(connected=False,error="MT5 subscription unavailable")
def inventory(directory,now=None,expected_identity=None):
    rows=[]
    for symbol,tf in manifest(directory):
        d=resolve(directory,None,dict(symbol=symbol,timeframe=tf),now,expected_identity)
        q=d.get("quote",{});rows.append(dict(symbol=symbol,timeframe=tf,connected=d.get("connected",False),tick_age_seconds=q.get("tick_age_seconds"),error=d.get("error")))
    return rows
