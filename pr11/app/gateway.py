"""Одна спроба — один worker, який тримає слот до закриття потоку."""
import os
import queue
import random
import threading
from dataclasses import replace
from time import monotonic,sleep

from . import provider,accounting,cache,costs
from .providers.base import ProviderError,Result
from .providers.mock import MockProvider
from .providers.openai_compat import OpenAICompatProvider

_DEFAULT_SLOTS=int(os.getenv("LLM_MAX_CONCURRENT","2"))
_SLOTS=threading.BoundedSemaphore(_DEFAULT_SLOTS)

def settings():
    return {"provider":os.getenv("LLM_PROVIDER","openai" if provider.active() else "mock"),
            "fallback":os.getenv("LLM_FALLBACK","none"),"model":provider.config()[2],
            "timeout":float(os.getenv("LLM_TIMEOUT","20")),
            "idle_timeout":float(os.getenv("LLM_IDLE_TIMEOUT","8")),
            "total_timeout":float(os.getenv("LLM_TOTAL_TIMEOUT","45")),
            "max_attempts":max(1,int(os.getenv("LLM_MAX_ATTEMPTS","3"))),
            "max_concurrent":_DEFAULT_SLOTS}

def make_provider(name):
    if name=="mock": return MockProvider()
    if name=="template":
        adapter=MockProvider()
        adapter.name="template"
        return adapter
    base,key,model=provider.config()
    return OpenAICompatProvider(base,key,model if name=="openai" else name,settings()["timeout"])

def _raise_if(cancelled,deadline):
    if cancelled(): raise ProviderError("cancelled","Скасовано.")
    if monotonic()>=deadline: raise ProviderError("total_timeout","Вичерпано загальний час.")

def _attempt(request,name,cfg,deadline,on_delta,on_status,cancelled):
    limit=min(deadline,monotonic()+cfg["timeout"])
    adapter=make_provider(name)
    result_model=("template-v1" if name=="template" else "mock-v1" if name=="mock" else request.model or adapter.model)
    out=queue.Queue(maxsize=32)
    stop=threading.Event()
    pieces=[]
    seen=None
    usage=None
    finish=None
    def put(kind,value=None):
        while not stop.is_set():
            try:
                out.put((kind,value),timeout=.05)
                return
            except queue.Full: pass
    def pump():
        locked=False
        hook=None
        measured=None
        failure=None
        start=monotonic()
        try:
            while not stop.is_set() and monotonic()<limit:
                locked=_SLOTS.acquire(timeout=.03)
                if locked: break
            if not locked or stop.is_set(): return
            hook=_before(request,adapter.name,result_model)
            put("started")
            stream=adapter.stream(request)
            try:
                for part in stream:
                    if part.usage: measured=part.usage
                    if stop.is_set(): break
                    put("fragment",part)
            finally: stream.close()
        except ProviderError as error:
            failure=error
        except Exception:
            failure=ProviderError("unavailable","Сервіс генерації недоступний.",retryable=True)
        finally:
            if locked: _SLOTS.release()
            if hook is not None: _after(hook,measured,failure,monotonic()-start,stop.is_set())
            put("error",failure) if failure else put("done")
    threading.Thread(target=pump,daemon=True).start()
    idle=float("inf")
    try:
        while True:
            _raise_if(cancelled,deadline)
            now=monotonic()
            if now>=limit:
                raise ProviderError("attempt_timeout","Перевищено час спроби.",retryable=True)
            if now>=idle:
                raise ProviderError("idle_timeout","Довго немає фрагментів потоку.",retryable=True)
            try: kind,value=out.get(timeout=min(.05,deadline-now,limit-now,idle-now))
            except queue.Empty: continue
            if kind=="started":
                idle=monotonic()+cfg["idle_timeout"]
                on_status({"status":"running"})
            elif kind=="error": raise value
            elif kind=="done":
                if not pieces: raise ProviderError("unavailable","Модель повернула порожню відповідь.",retryable=True)
                return Result("".join(pieces),adapter.name,result_model,usage,finish)
            else:
                idle=monotonic()+cfg["idle_timeout"]
                if value.usage: usage=value.usage
                if value.finish_reason: finish=value.finish_reason
                if value.text:
                    pieces.append(value.text)
                    if sum(map(len,pieces))>40000: raise ProviderError("size","Занадто довга відповідь.")
                    on_delta(value.text)
    except ProviderError as err:
        err.partial=bool(pieces)
        raise
    finally:
        stop.set()

def _before(request,provider_name,model):
    return accounting.before(request,provider_name,model)

def _after(hook,usage,error,elapsed,cancelled):
    accounting.after(hook,usage,error,elapsed,cancelled)

def _generate(request,on_delta,on_status,is_cancelled):
    cfg=settings()
    start=monotonic()
    deadline=start+cfg["total_timeout"]
    on_status({"status":"queued"})
    name=cfg["provider"]
    if name=="openai" and not provider.config()[1]:
        name="mock"
    fallback=cfg["fallback"]
    names=[(name,False)]*cfg["max_attempts"]
    if fallback not in ("none","",name): names.append((fallback,True))
    for number,(chosen,backup) in enumerate(names,1):
        _raise_if(is_cancelled,deadline)
        metadata=request.metadata|{"attempt":number,"fallback":backup}
        if chosen=="template":
            metadata["mock_reply"]="Звернення отримано. Оператор перевірить факти та уточнить наступний крок."
        on_status({"attempt":number,"provider":"mock" if chosen=="mock" else "template" if chosen=="template" else "openai","fallback":backup})
        attempt=replace(request,model=None if backup else request.model,metadata=metadata)
        try:
            result=_attempt(attempt,chosen,cfg,deadline,on_delta,on_status,is_cancelled)
            result.elapsed=monotonic()-start
            return result
        except ProviderError as error:
            if getattr(error,"partial",False) or not error.retryable or number==len(names):
                raise
            delay=max(error.retry_after or 0,min(float(os.getenv("LLM_BACKOFF_MAX","8")),
                float(os.getenv("LLM_BACKOFF_BASE","0.1"))*2**(number-1))*random.uniform(.75,1.25))
            if monotonic()+delay>=deadline:
                raise ProviderError("total_timeout","Пауза повтору не вміщується в бюджет часу.") from None
            on_status({"retry_in":round(delay,3),"kind":error.kind})
            until=monotonic()+delay
            while monotonic()<until:
                _raise_if(is_cancelled,deadline)
                sleep(min(.03,max(0,until-monotonic())))
    raise ProviderError("unavailable","Немає доступного провайдера.")



def generate(request,on_delta,on_status,is_cancelled):
    version=request.metadata.get("prompt_version","1")
    key=cache.make_key(request,version)
    if is_cancelled(): raise ProviderError("cancelled","Скасовано.")
    if not request.metadata.get("fresh"):
        saved=cache.get(key)
        if saved is not None:
            saved.cached=True
            saved.cost=0.0
            saved.elapsed=0.0
            accounting.log("cache_hit",request_id=request.metadata.get("trace_id"),model=saved.model,prompt_version=version,cost_usd=0.0)
            on_status({"status":"running","cached":True,"provider":saved.provider})
            on_delta(saved.text)
            return saved
        accounting.log("cache_miss",request_id=request.metadata.get("trace_id"),prompt_version=version)
    else:
        accounting.log("cache_bypass",request_id=request.metadata.get("trace_id"),prompt_version=version)
    def status(change):
        if change.get("retry_in") is not None:
            accounting.log("llm_retry",request_id=request.metadata.get("trace_id"),kind=change.get("kind"),delay_s=change["retry_in"],prompt_version=version)
        if "fallback" in change: result_status.update(fallback=change["fallback"])
        on_status(change)
    result_status={}
    result=_generate(request,on_delta,status,is_cancelled)
    result.cached=False
    result.cost=costs.estimate(result.usage,provider=result.provider,model=result.model)
    if not result_status.get("fallback"):
        cache.put(key,result)
    return result
