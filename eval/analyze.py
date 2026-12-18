from collections import Counter, defaultdict
from statistics import median
import argparse
import json
from pathlib import Path

def analyze(path):
    events = [json.loads(row) for row in path.read_text(encoding="utf-8").splitlines()]
    times = defaultdict(list)
    daily = Counter()
    for event in events:
        if "ms" in event:
            times[event["stage"]].append(event["ms"])
        if "cost_usd" in event:
            daily[event["at"][:10]] += event["cost_usd"]
    return {
        "stage_p50_ms": {k:round(median(v),3) for k,v in times.items()},
        "errors": Counter(e["kind"] for e in events if e.get("kind")),
        "cache_hits": sum(e.get("cached") is True for e in events),
        "retries":sum(e.get("attempt",1)>1 for e in events),
        "daily_cost_usd":daily,
        "provider_calls":sum(e["stage"]=="provider" for e in events),
    }

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("log",type=Path)
    print(json.dumps(analyze(parser.parse_args().log),indent=2,ensure_ascii=False))
