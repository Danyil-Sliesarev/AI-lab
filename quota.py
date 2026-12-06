"""Керування темпом тільки для живого оцінювання. Ключі не зберігаються."""
import os
from pathlib import Path
import sqlite3
from time import sleep,time

def _update(model,interval,release=None):
    if not os.getenv("AI_LIVE_RATE_DB"): return 0
    file=Path(os.environ["AI_LIVE_RATE_DB"])
    file.parent.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(file,timeout=10)
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("CREATE TABLE IF NOT EXISTS permits (model TEXT PRIMARY KEY, available REAL)")
        current=conn.execute("SELECT available FROM permits WHERE model=?",(model,)).fetchone()
        now=time()
        previous=current[0] if current else now
        start=max(now,previous)
        available=max(start,release) if release is not None else start+interval
        conn.execute("INSERT OR REPLACE INTO permits VALUES (?,?)",(model,available))
        conn.commit()
        return max(0,start-now)
    finally:
        conn.close()

def acquire(model):
    delay=_update(model,float(os.getenv("AI_LIVE_INTERVAL","4")))
    if delay: sleep(delay)

def recommended(error):
    header=getattr(getattr(error,"response",None),"headers",{}).get("retry-after")
    body=getattr(error,"body",None)
    if isinstance(body,dict):
        body=body.get("error",body)
        for part in body.get("details",[]):
            if part.get("retryDelay"):
                header=part["retryDelay"]
                break
    try: return min(70,max(1,float(str(header).removesuffix("s"))))
    except (ValueError,TypeError): return 25

def defer(model,seconds):
    _update(model,0,time()+seconds)
