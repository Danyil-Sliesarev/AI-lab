import json
import os
from pathlib import Path
from time import monotonic, sleep
from app import gateway,jobs,limits,samples
from app.providers.base import ProviderError

rows=[]
sample=samples.all_samples()[0]
scenes=[
    ("normal",{}),("attempt_timeout",{"LLM_TIMEOUT":".045","MOCK_FIRST_DELAY_MS":"130"}),
    ("idle_timeout",{"LLM_IDLE_TIMEOUT":".04","MOCK_FIRST_DELAY_MS":"130"}),
    ("total_timeout",{"LLM_TOTAL_TIMEOUT":".04","MOCK_FIRST_DELAY_MS":"130"}),
    ("transient_retry",{"MOCK_FAIL_FIRST":"1"}),("permanent_error",{"MOCK_FAILURE_RATE":"1"}),
    ("fallback",{"MOCK_FAILURE_RATE":"1","LLM_FALLBACK":"template"}),
    ("no_retry_auth",{"MOCK_FAILURE_RATE":"1","MOCK_FAILURE_KIND":"auth"}),
    ("retry_after",{"MOCK_FAIL_FIRST":"1","MOCK_FAILURE_KIND":"rate_limit","MOCK_RETRY_AFTER":".12"}),
    ("mid_stream",{"MOCK_FAILURE_RATE":"1","MOCK_FAILURE_KIND":"mid_stream"}),
    ("retry_exceeds_budget",{"MOCK_FAIL_FIRST":"1","MOCK_FAILURE_KIND":"rate_limit","MOCK_RETRY_AFTER":"3","LLM_TOTAL_TIMEOUT":".2"}),
]
base={"LLM_PROVIDER":"mock","LLM_FALLBACK":"none","LLM_TIMEOUT":".7","LLM_IDLE_TIMEOUT":".4",
      "LLM_TOTAL_TIMEOUT":"1.4","LLM_MAX_ATTEMPTS":"2","MOCK_FIRST_DELAY_MS":"18","MOCK_DELAY_MS":"4",
      "MOCK_FAILURE_RATE":"0","MOCK_FAIL_FIRST":"0","MOCK_FAILURE_KIND":"unavailable","LLM_BACKOFF_BASE":".03"}

def snapshot(name,draft,settings):
    events=list(jobs.subscribe(draft.draft_id,heartbeat=.3))
    assert jobs.get(draft.draft_id).status==draft.status
    return {"scenario":name,"config":settings,"status":draft.status,"attempts":draft.attempts,"elapsed":draft.elapsed,
            "error":draft.error,"provider":draft.provider,"fallback":draft.fallback,
            "events":[event for event in events if event is not None]}

for name,config in scenes:
    os.environ.update(base | config)
    rows.append(snapshot(name,jobs.start(sample,"eval"),config))
    sleep(.15)
os.environ.update(base)
draft=jobs.start(sample,"eval")
jobs.cancel(draft.draft_id)
rows.append(snapshot("cancel_running",draft,{}))
items=[jobs.start(sample,f"client-{i}") for i in range(5)]
rows.extend(snapshot("burst",draft,{}) for draft in items)
assert jobs.cancel(items[0].draft_id).status=="done"
rows.append(snapshot("cancel_done",items[0],{}))
os.environ["RATE_LIMIT_PER_MINUTE"]="2"
limits.acquire("limit")
limits.acquire("limit")
try: limits.acquire("limit")
except limits.RateLimited as error: rows.append({"scenario":"rate_limit","retry_after":error.retry_after})
else: raise AssertionError("Ліміт не спрацював.")
del os.environ["LLM_PROVIDER"]
if os.getenv("LLM_API_KEY"):
    for case in samples.all_samples()[:5]:
        rows.append(snapshot("real_api",jobs.start(case,"eval-real"),{}))
assert rows[0]["status"]=="done"
assert next(row for row in rows if row["scenario"]=="fallback")["fallback"]
Path("eval/results.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
print([(row["scenario"],row.get("status",429),row.get("attempts")) for row in rows])
