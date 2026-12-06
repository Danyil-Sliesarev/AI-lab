from dataclasses import replace
import os
import random
from time import sleep,perf_counter

from .base import Chunk,ProviderError,Result

class MockProvider:
    name="mock"

    def stream(self,request):
        kind=os.getenv("MOCK_FAILURE_KIND","unavailable")
        rate=float(os.getenv("MOCK_FAILURE_RATE","0"))
        first=int(os.getenv("MOCK_FAIL_FIRST","0"))
        failure=(not request.metadata.get("fallback") and
                 (random.random()<rate or request.metadata.get("attempt",1)<=first))
        sleep(float(os.getenv("MOCK_FIRST_DELAY_MS","50"))/1000)
        if failure and kind!="mid_stream":
            if kind=="timeout": sleep(float(os.getenv("MOCK_TIMEOUT_DELAY","2")))
            raise ProviderError(kind,"Змодельований збій.",retryable=kind in {"timeout","rate_limit","unavailable"},
                               retry_after=float(os.getenv("MOCK_RETRY_AFTER","0.1")) if kind=="rate_limit" else None)
        value=request.metadata.get("mock_reply") or "Передаємо звернення оператору для уточнення."
        delay=float(os.getenv("MOCK_DELAY_MS","5"))/1000
        for off in range(0,len(value),48):
            if off:
                sleep(delay)
            if failure and kind=="mid_stream" and off>=48:
                raise ProviderError("unavailable","Потік обірвався.",retryable=True)
            yield Chunk(value[off:off+48])
        input_count=sum((len(str(m.get("content","")).encode())+3)//4 for m in request.messages)
        output_count=(len(value.encode())+3)//4
        yield Chunk("",{"prompt_tokens":input_count,"completion_tokens":output_count,
                        "total_tokens":input_count+output_count},"stop")

    def complete(self,request):
        started=perf_counter()
        chunks=list(self.stream(request))
        return Result("".join(c.text for c in chunks),self.name,"mock-v1",chunks[-1].usage,"stop",perf_counter()-started)
