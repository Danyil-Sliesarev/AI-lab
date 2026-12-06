"""Журнал метаданих. У лог не потрапляє текст звернень чи відповіді."""
import json
import os
from pathlib import Path
from threading import Lock
from datetime import datetime,timezone

from . import budget,costs,provider

_lock=Lock()

def log(event,**fields):
    p=Path(os.getenv("LOG_FILE","logs/app.jsonl"))
    p.parent.mkdir(parents=True,exist_ok=True)
    row={"time":datetime.now(timezone.utc).isoformat(),"event":event}|fields
    with _lock, p.open("a",encoding="utf-8") as file:
        file.write(json.dumps(row,ensure_ascii=False)+"\n")

def before(request,adapter,model):
    expected=costs.estimate({"prompt_tokens":sum(provider.estimate(str(m)) for m in request.messages)+10,
                             "completion_tokens":request.max_tokens},provider=adapter,model=model)
    labels={"request_id":request.metadata.get("trace_id") or request.metadata.get("request_id"),
            "sample_id":request.metadata.get("request_id"),"provider":adapter,"model":model,
            "prompt_version":request.metadata.get("prompt_version"),"attempt":request.metadata.get("attempt"),
            "fallback":request.metadata.get("fallback",False)}
    try: hold=budget.reserve(expected or 0)
    except budget.BudgetExceeded:
        log("budget_rejected",status="rejected",kind="budget_exceeded",**labels)
        raise
    return hold,labels

def after(hook,usage,error,elapsed,cancelled):
    hold,labels=hook
    value=costs.estimate(usage,provider=labels["provider"],model=labels["model"])
    budget.settle(hold,value)
    log("llm_call",status="error" if error or cancelled else "ok",
        kind=error.kind if error else "cancelled" if cancelled else None,
        duration_ms=round(elapsed*1000,3),usage=usage,cost_usd=value,**labels)
