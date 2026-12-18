from collections import deque
from hashlib import sha256
import json
from threading import Lock
from time import monotonic
from .context import DATA, SCHEMA_VERSION, context
from .gateway import Gateway
from .models import Card, Prediction, Result, ServiceError

class Service:
    def __init__(self, settings, provider, storage, telemetry):
        self.settings, self.provider, self.storage, self.telemetry = settings, provider, storage, telemetry
        self.gateway = Gateway(settings, provider, storage, telemetry)
        raw_cards = (DATA/"cards.json").read_bytes()
        self.cards = json.loads(raw_cards)
        profile = (DATA/"profile.json").read_bytes()
        self.data_version = sha256(raw_cards+profile).hexdigest()
        self.requests = deque()
        self.lock = Lock()

    def limit(self):
        now = monotonic()
        with self.lock:
            while self.requests and self.requests[0]<=now-60:
                self.requests.popleft()
            if len(self.requests)>=self.settings.per_minute:
                raise ServiceError("user_limit")
            self.requests.append(now)

    def lookup(self, request, category, request_id, deadline):
        if category=="unknown":
            return None, False
        start = monotonic()
        try:
            if self.settings.card_failure:
                raise ServiceError("unavailable")
            if hasattr(self.provider,"find_card"):
                remaining = deadline-monotonic()
                if remaining<=0:
                    raise ServiceError("timeout")
                card_id = self.gateway.execute(lambda: self.provider.find_card(request,category),
                                               min(self.settings.attempt_timeout,remaining))
            else:
                matched = next((c for c in self.cards if c["category"]==category
                                and any(t in request.text.casefold() for t in c["terms"])), None)
                card_id = matched["id"] if matched else None
            card = next((c for c in self.cards if c["id"]==card_id and c["category"]==category), None)
            self.telemetry.event(request_id,"lookup",status="found" if card else "empty",
                                 ms=round(1000*(monotonic()-start),3),source="cards.v1")
            return Card(**{k:card[k] for k in ("id","title","note")}) if card else None, False
        except ServiceError as exc:
            self.telemetry.event(request_id,"lookup",status="degraded",kind=exc.kind,
                                 ms=round(1000*(monotonic()-start),3),source="cards.v1")
            return None, True

    def triage(self, ticket, request_id):
        deadline = monotonic()+self.settings.total_timeout
        self.limit()
        request = context(ticket.text)
        self.telemetry.event(request_id,"context",template=request.template,chars=len(request.text),
                             source="profile.v1")
        key = sha256(json.dumps([request.text,request.template,SCHEMA_VERSION,self.data_version,
                                 self.settings.provider,self.settings.model,self.settings.model_revision,
                                 self.settings.access_token.get_secret_value()]).encode()).hexdigest()
        can_cache = self.settings.cache_ttl and self.settings.ai_enabled and not self.settings.card_failure
        if can_cache and not ticket.bypass_cache:
            cached = self.storage.get(key)
            if cached:
                data = Result.model_validate_json(cached)
                self.telemetry.event(request_id,"cache",cached=True)
                return data.model_copy(update={"request_id":request_id,"cached":True})
        degraded = not self.settings.ai_enabled
        if degraded:
            prediction = Prediction(category="unknown")
        else:
            try:
                prediction = self.gateway.predict(request,request_id,deadline)
            except ServiceError as exc:
                if exc.kind not in {"unavailable","timeout"}:
                    raise
                prediction, degraded = Prediction(category="unknown"), True
        card, lookup_failed = self.lookup(request,prediction.category,request_id,deadline)
        result = Result(request_id=request_id,category=prediction.category,card=card,
                        status="needs_review" if prediction.category=="unknown" else "suggested",
                        mode="manual" if degraded else "no_card" if lookup_failed else self.settings.provider)
        if can_cache and not (degraded or lookup_failed):
            self.storage.put(key,result.model_dump_json(),self.settings.cache_ttl)
        self.telemetry.event(request_id,"result",status=result.status,cached=False,mode=result.mode,
                             ms=round(1000*(monotonic()-(deadline-self.settings.total_timeout)),3))
        return result
