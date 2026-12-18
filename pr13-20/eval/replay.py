import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from fastapi.testclient import TestClient
from app.main import create_app
from app.settings import Settings
from .analyze import analyze

def main():
    reports={}
    with TemporaryDirectory(ignore_cleanup_errors=True) as base:
        for name,ttl in [("off",0),("on",3600)]:
            work=Path(base)/name
            settings=Settings(provider="mock",db_path=work/"db.sqlite",log_file=work/"log.jsonl",
                              cache_ttl=ttl,mock_delay=0.03,daily_limit=100,per_minute=30)
            start=perf_counter()
            with TestClient(create_app(settings)) as client:
                for _ in range(5):
                    for text in ("Принтер зажував папір","Проєктор не бачить HDMI"):
                        response=client.post("/api/triage",headers={"X-Access-Token":"demo-local"},json={"text":text})
                        response.raise_for_status()
            reports[name]=analyze(settings.log_file)|{"total_ms":round(1000*(perf_counter()-start),3)}
    Path("eval/cache-demo.json").write_text(json.dumps(reports,indent=2,ensure_ascii=False)+chr(10),
                                           encoding="utf-8",newline=chr(10))

if __name__=="__main__":
    main()
