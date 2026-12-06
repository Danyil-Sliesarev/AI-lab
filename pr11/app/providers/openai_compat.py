from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
from time import perf_counter

from .. import provider
from .base import Chunk,ProviderError,Result

def to_error(exc):
    mapped=provider.translate(exc)
    header=getattr(getattr(exc,"response",None),"headers",{}).get("retry-after")
    try:
        retry=float(header) if header else None
    except ValueError:
        try: retry=max(0,(parsedate_to_datetime(header)-datetime.now(timezone.utc)).total_seconds())
        except (ValueError,TypeError): retry=None
    return ProviderError(mapped.kind,str(mapped),retryable=mapped.kind in ("timeout","unavailable","rate_limit"),retry_after=retry)

class OpenAICompatProvider:
    name="openai"

    def __init__(self,base_url,api_key,model,timeout):
        self.base_url=base_url
        self.api_key=api_key
        self.model=model
        self.timeout=timeout

    def stream(self,request):
        from openai import OpenAI
        if not self.api_key: raise ProviderError("auth","Ключ API відсутній.")
        try:
            with OpenAI(base_url=self.base_url,api_key=self.api_key,timeout=self.timeout,max_retries=0) as client:
                with client.chat.completions.create(model=request.model or self.model,messages=request.messages,
                       temperature=request.temperature,max_tokens=request.max_tokens,stream=True,
                       stream_options={"include_usage":True}) as stream:
                    for part in stream:
                        usage=part.usage.model_dump() if part.usage else None
                        choice=part.choices[0] if part.choices else None
                        yield Chunk(choice.delta.content or "" if choice else "",usage,choice.finish_reason if choice else None)
        except Exception as exc:
            raise to_error(exc) from None

    def complete(self,request):
        start=perf_counter()
        chunks=list(self.stream(request))
        return Result("".join(c.text for c in chunks),self.name,request.model or self.model,
                      next((c.usage for c in reversed(chunks) if c.usage),None),
                      next((c.finish_reason for c in reversed(chunks) if c.finish_reason),None),perf_counter()-start)
