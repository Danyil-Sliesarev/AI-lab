from collections import Counter
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from threading import RLock
import time

from . import provider
from .providers.base import Result

_counts=Counter()
_memory={}
_lock=RLock()

def settings():
    return {"enabled":os.getenv("CACHE_ENABLED","1")=="1","ttl_seconds":int(os.getenv("CACHE_TTL_SECONDS","3600")),
            "max_entries":int(os.getenv("CACHE_MAX_ENTRIES","500"))}

def make_key(request,prompt_version):
    body={"messages":request.messages,"prompt_version":prompt_version,"customer_id":request.metadata.get("customer_id"),
          "provider":os.getenv("LLM_PROVIDER","openai" if provider.active() else "mock"),"model":request.model or provider.config()[2],
          "max_tokens":request.max_tokens,"temperature":request.temperature}
    return hashlib.sha256(json.dumps(body,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

def _database():
    filename=os.getenv("CACHE_FILE","state/cache.sqlite")
    if not filename: return None
    path=Path(filename)
    path.parent.mkdir(exist_ok=True,parents=True)
    db=sqlite3.connect(path,timeout=10)
    db.execute("CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, expires REAL, payload TEXT)")
    return db

def get(key):
    if not settings()["enabled"]: return None
    now=time.time()
    with _lock:
        db=_database()
        if db is not None:
            try: row=db.execute("SELECT expires,payload FROM cache WHERE key=?",(key,)).fetchone()
            finally: db.close()
        else: row=_memory.get(key)
        valid=bool(row and row[0]>now)
        _counts["hits" if valid else "misses"]+=1
        return Result(**json.loads(row[1])) if valid else None

def put(key,result):
    cfg=settings()
    if not cfg["enabled"] or cfg["ttl_seconds"]<=0 or cfg["max_entries"]<=0: return
    expires=time.time()+cfg["ttl_seconds"]
    value=json.dumps(asdict(result),ensure_ascii=False)
    with _lock:
        db=_database()
        if db is not None:
            try:
                with db:
                    db.execute("DELETE FROM cache WHERE expires<=?",(time.time(),))
                    db.execute("INSERT OR REPLACE INTO cache VALUES (?,?,?)",(key,expires,value))
                    db.execute("DELETE FROM cache WHERE key IN (SELECT key FROM cache ORDER BY expires DESC LIMIT -1 OFFSET ?)",
                               (cfg["max_entries"],))
            finally: db.close()
        else:
            _memory[key]=(expires,value)
            for stale in sorted(_memory,key=lambda k:_memory[k][0],reverse=True)[cfg["max_entries"]:]:
                del _memory[stale]

def stats():
    with _lock:
        db=_database()
        if db is not None:
            try: n=db.execute("SELECT COUNT(*) FROM cache WHERE expires>?",(time.time(),)).fetchone()[0]
            finally: db.close()
        else: n=sum(expires>time.time() for expires,_ in _memory.values())
        return settings()|{"hits":_counts["hits"],"misses":_counts["misses"],"entries":n}
