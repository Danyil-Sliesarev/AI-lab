import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime,timedelta,timezone
from pathlib import Path
from .providers.base import ProviderError

class BudgetExceeded(ProviderError):
    def __init__(self,spent,limit,resets_at):
        super().__init__("budget_exceeded","Денний бюджет вичерпано.")
        self.spent,self.limit,self.resets_at=spent,limit,resets_at

def settings():
    return {"daily_usd":float(os.getenv("BUDGET_DAILY_USD","1.00")),
            "warn_at":float(os.getenv("BUDGET_WARN_AT",".8"))}

def clock():
    today=datetime.now(timezone.utc).date()
    return today.isoformat(),(today+timedelta(days=1)).isoformat()+"T00:00:00Z"

@contextmanager
def tx():
    path=Path(os.getenv("BUDGET_FILE") or "state/budget.sqlite")
    path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path,timeout=10)
    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS calls (id TEXT PRIMARY KEY, day TEXT, amount REAL, pending INTEGER)")
        yield db
        db.commit()
    finally: db.close()

def totals(db,day):
    row=db.execute("SELECT COALESCE(SUM(amount),0), COALESCE(SUM(CASE WHEN pending=1 THEN amount ELSE 0 END),0) FROM calls WHERE day=?",(day,)).fetchone()
    return tuple(map(float,row))

def check(expected_cost=None):
    day,reset=clock()
    with tx() as db:
        amount,_=totals(db,day)
        limit=settings()["daily_usd"]
        if amount>=limit or amount+(expected_cost or 0)>limit:
            raise BudgetExceeded(amount,limit,reset)

def reserve(value):
    day,reset=clock()
    with tx() as db:
        amount,_=totals(db,day)
        limit=settings()["daily_usd"]
        if value>0 and (amount>=limit or amount+value>limit+1e-12):
            raise BudgetExceeded(amount,limit,reset)
        key=uuid.uuid4().hex
        db.execute("INSERT INTO calls VALUES (?,?,?,1)",(key,day,value))
    return key

def settle(key,actual):
    with tx() as db:
        # Якщо точна ціна невідома, зберігаємо резерв як консервативний дебет.
        db.execute("UPDATE calls SET amount=COALESCE(?,amount),pending=0 WHERE id=?", (actual,key))

def record(cost):
    if cost is not None: settle(reserve(cost),cost)

def status():
    day,reset=clock()
    with tx() as db: amount,pending=totals(db,day)
    cfg=settings()
    limit=cfg["daily_usd"]
    return {"spent_usd":amount-pending,"reserved_usd":pending,"limit_usd":limit,
            "remaining_usd":max(0,limit-amount),"resets_at":reset,
            "warn":amount>=limit*cfg["warn_at"],"exceeded":amount>=limit}
