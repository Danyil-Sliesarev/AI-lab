from dataclasses import dataclass,field,replace
from datetime import datetime,timezone
from time import monotonic
import threading
import uuid

from . import drafting,gateway
from .providers.base import ProviderError

TERMINAL={"done","failed","cancelled"}

@dataclass
class Draft:
    draft_id: str
    request_id: str
    client: str
    status: str="queued"
    text: str=""
    attempts: int=0
    provider: str | None=None
    model: str | None=None
    fallback: bool=False
    error: dict | None=None
    usage: dict | None=None
    elapsed: dict=field(default_factory=dict)
    warnings: list[str]=field(default_factory=list)
    created_at: str=""
    updated_at: str=""
    events: list[dict]=field(default_factory=list)
    cached: bool=False
    cost_usd: float | None=None

_changed=threading.Condition(threading.RLock())
_drafts={}

def _now():
    return datetime.now(timezone.utc).isoformat()

def new_draft(request_id,client):
    with _changed:
        if sum(d.status not in TERMINAL for d in _drafts.values())>=50:
            raise ProviderError("queue_full","Черга заповнена.")
        while len(_drafts)>=200:
            old=next((k for k,d in _drafts.items() if d.status in TERMINAL),None)
            if old is None: break
            del _drafts[old]
        draft=Draft(uuid.uuid4().hex,request_id,client,created_at=_now(),updated_at=_now())
        _drafts[draft.draft_id]=draft
        return draft

def get(draft_id):
    with _changed: return _drafts.get(draft_id)

def list_drafts(limit=50):
    with _changed: return list(reversed(list(_drafts.values())))[:limit]

def emit(draft,event,data=None):
    with _changed:
        draft.events.append({"id":len(draft.events)+1,"event":event,"data":data or {}})
        draft.updated_at=_now()
        _changed.notify_all()

def subscribe(draft_id,since=0,heartbeat=15):
    since=max(since,0)
    while True:
        with _changed:
            draft=_drafts.get(draft_id)
            if draft is None: return
            pending=draft.events[since:]
            if not pending and draft.status in TERMINAL: return
            if not pending:
                _changed.wait(timeout=heartbeat)
                pending=draft.events[since:]
        if not pending: yield None
        for item in pending: yield item
        since+=len(pending)

def start(sample,client,fresh=False):
    request=drafting.build_request(sample)
    draft=new_draft(sample["id"],client)
    request=replace(request,metadata=request.metadata|{"trace_id":draft.draft_id,"fresh":fresh})
    def execute():
        began=monotonic()
        def delta(text):
            with _changed:
                if draft.status in TERMINAL: return
                draft.elapsed.setdefault("first_chunk",monotonic()-began)
                draft.text+=text
                emit(draft,"delta",{"text":text,"delta":text})
        def status(change):
            with _changed:
                if draft.status in TERMINAL: return
                for field_name in ("provider","fallback","status","cached"):
                    if field_name in change: setattr(draft,field_name,change[field_name])
                if "attempt" in change: draft.attempts=change["attempt"]
                emit(draft,"status",change)
        try:
            result=gateway.generate(request,delta,status,lambda:draft.status=="cancelled")
            with _changed:
                if draft.status in TERMINAL: return
                draft.text=result.text
                draft.status="done"
                draft.elapsed["total"]=monotonic()-began
                draft.provider=result.provider
                draft.model=result.model
                draft.usage=result.usage
                draft.cost_usd=_cost(result) if not draft.cached else 0
                draft.warnings=drafting.check(result.text,sample)
                emit(draft,"done",{k:v for k,v in vars(draft).items() if k not in ("events","client")})
        except Exception as error:
            with _changed:
                if draft.status in TERMINAL: return
                draft.error={"kind":getattr(error,"kind","unavailable"),
                             "message":str(error) if isinstance(error,ProviderError) else "Не вдалося створити чернетку."}
                draft.elapsed["total"]=monotonic()-began
                draft.status="failed"
                emit(draft,"error",draft.error)
    threading.Thread(target=execute,daemon=True).start()
    return draft

def _cost(result):
    return getattr(result,"cost",None)

def cancel(draft_id):
    with _changed:
        draft=_drafts.get(draft_id)
        if draft is None: raise KeyError(draft_id)
        if draft.status in TERMINAL: return draft
        draft.status="cancelled"
        emit(draft,"cancelled",{"status":"cancelled"})
        return draft

