import json
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime, timezone

class Telemetry:
    fields = {"provider", "model", "template", "schema", "attempt", "ms", "kind", "status",
              "cached", "mode", "chars", "tokens", "cost_usd", "breaker", "source"}

    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.logger = logging.getLogger(str(path.resolve()))
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
        if not self.logger.handlers:
            self.logger.addHandler(RotatingFileHandler(path, maxBytes=1_000_000, backupCount=2, encoding="utf-8"))

    def event(self, request_id, stage, **fields):
        data = {"at": datetime.now(timezone.utc).isoformat(), "request_id": request_id, "stage": stage}
        data.update((k,v) for k,v in fields.items() if k in self.fields)
        self.logger.info(json.dumps(data, ensure_ascii=False))
