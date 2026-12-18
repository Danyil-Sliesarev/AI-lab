from concurrent.futures import ThreadPoolExecutor, TimeoutError
from random import uniform
from threading import Lock
from time import monotonic, sleep
from pydantic import ValidationError
from .context import SCHEMA_VERSION
from .models import Prediction, ServiceError

class Gateway:
    def __init__(self, settings, provider, storage, log):
        self.settings, self.provider, self.storage, self.log = settings, provider, storage, log
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="triage")
        self.slot = Lock()
        self.lock = Lock()
        self.failures = 0
        self.until = 0.0

    @property
    def breaker(self):
        with self.lock:
            return "open" if monotonic()<self.until else "closed"

    def note(self, failure):
        with self.lock:
            self.failures = self.failures+1 if failure else 0
            if self.failures>=3:
                self.until = monotonic()+15
                self.failures = 0

    def execute(self, operation, limit):
        if not self.slot.acquire(blocking=False):
            raise ServiceError("busy")
        try:
            future = self.executor.submit(operation)
        except BaseException:
            self.slot.release()
            raise
        future.add_done_callback(lambda _: self.slot.release())
        try:
            return future.result(timeout=limit)
        except TimeoutError:
            future.cancel()
            raise ServiceError("timeout") from None

    def predict(self, request, request_id, deadline):
        if self.breaker=="open":
            raise ServiceError("unavailable")
        for attempt in (1, 2):
            remaining = deadline-monotonic()
            if remaining<=0:
                raise ServiceError("timeout")
            if self.slot.locked():
                raise ServiceError("busy")
            if not self.storage.reserve(self.settings.daily_limit):
                raise ServiceError("budget")
            start = monotonic()
            kind = None
            try:
                raw = self.execute(lambda: self.provider.predict(request), min(remaining,self.settings.attempt_timeout))
                result = Prediction.model_validate(raw)
                self.note(False)
                return result
            except ValidationError:
                kind = "invalid_output"
            except ServiceError as exc:
                kind = exc.kind
                if kind in {"timeout","unavailable"}:
                    self.note(True)
            except Exception:
                kind = "internal"
                raise
            finally:
                self.log.event(request_id,"provider",provider=self.settings.provider,model=self.settings.model,
                               template=request.template,schema=SCHEMA_VERSION,attempt=attempt,
                               source="profile.v1",chars=len(request.text),ms=round(1000*(monotonic()-start),3),
                               kind=kind,status="error" if kind else "ok",cost_usd=0,breaker=self.breaker)
            pause = 0.12 + uniform(0,0.06)
            if (attempt==2 or kind not in {"unavailable","timeout","invalid_output"}
                    or self.slot.locked() or self.breaker=="open" or monotonic()+pause>=deadline):
                raise ServiceError(kind)
            sleep(pause)

    def close(self):
        self.executor.shutdown(wait=False, cancel_futures=True)
