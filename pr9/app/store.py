import json
import os
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from .state import Run,Step

@contextmanager
def tx():
    root=Path(os.getenv("RUNS_DIR") or Path(__file__).resolve().parents[1]/"state")
    root.mkdir(exist_ok=True,parents=True)
    db=sqlite3.connect(root/"workflow.sqlite",timeout=10)
    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS actions(id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        yield db
        db.commit()
    finally:
        db.close()

def unpack(payload):
    item=json.loads(payload)
    item["steps"]=[Step(**s) for s in item["steps"]]
    return Run(**item)

def put(db,run):
    db.execute("INSERT INTO runs VALUES (?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
               (run.run_id,json.dumps(asdict(run),ensure_ascii=False)))

def save(run):
    with tx() as db: put(db,run)

def fetch(db,run_id):
    row=db.execute("SELECT payload FROM runs WHERE id=?",(run_id,)).fetchone()
    return unpack(row[0]) if row else None

def load(run_id):
    with tx() as db: return fetch(db,run_id)

def action(db,key):
    row=db.execute("SELECT payload FROM actions WHERE id=?",(key,)).fetchone()
    return json.loads(row[0]) if row else None

def save_action(db,key,result):
    db.execute("INSERT INTO actions VALUES (?,?)",(key,json.dumps(result,ensure_ascii=False)))

def list_runs(status=None):
    with tx() as db:
        rows=[unpack(r[0]) for r in db.execute("SELECT payload FROM runs ORDER BY rowid DESC LIMIT 200")]
    return [r for r in rows if not status or r.status==status]
