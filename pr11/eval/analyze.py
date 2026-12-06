"""Зведення JSONL-журналу або збереженого локального порівняння."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
from statistics import median

def time_of(row):
    return row.get("time",row.get("ts",""))

def load(path,since=None):
    if path.suffix==".json":
        return [r for batch in json.loads(path.read_text(encoding="utf-8")) for r in batch["calls"]
                if not since or time_of(r)>=since]
    rows=[]
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        try: row=json.loads(line)
        except ValueError: continue
        if not since or time_of(row)>=since: rows.append(row)
    return rows

def percentile(values,p):
    ordered=sorted(values)
    return ordered[round((len(ordered)-1)*p)] if ordered else None

def analyze(records):
    calls=[r for r in records if r.get("event")=="llm_call"]
    timings=[r["duration_ms"] for r in calls if r.get("duration_ms") is not None]
    groups=defaultdict(list)
    for r in calls: groups[r.get("request_id")].append(r)
    spent=defaultdict(float)
    token_counts=Counter()
    for r in calls:
        cost=r.get("cost_usd")
        if cost is not None: spent[(time_of(r)[:10],r.get("model"))]+=cost
        for key in ("prompt_tokens","completion_tokens"):
            token_counts[key]+=(r.get("usage") or {}).get(key,0) or 0
    hits=sum(r.get("event")=="cache_hit" for r in records)
    misses=sum(r.get("event")=="cache_miss" for r in records)
    return {
        "events":dict(Counter(r.get("event","unknown") for r in records)),
        "latency_ms":{"p50":median(timings) if timings else None,"p95":percentile(timings,.95)},
        "slowest":[{k:r.get(k) for k in ("request_id","model","provider","attempt","duration_ms")}
                   for r in sorted(calls,key=lambda r:r.get("duration_ms",0),reverse=True)[:10]],
        "failures":dict(Counter(r.get("kind") for r in calls if r.get("status")=="error")),
        "successful_retry":sum(len(g)>1 and g[-1].get("status")=="ok" for g in groups.values()),
        "repeated_samples":dict(Counter(r.get("sample_id") for r in calls).most_common(10)),
        "spent_usd":sum(spent.values()),"unknown_cost":sum(r.get("cost_usd") is None for r in calls),
        "per_day_model":[{"day":d,"model":m,"usd":v} for (d,m),v in spent.items()],
        "tokens":dict(token_counts),"cache":{"hits":hits,"misses":misses,"hit_share":hits/(hits+misses) if hits+misses else None},
    }

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log",type=Path,nargs="?",default=Path("logs/app.jsonl"))
    parser.add_argument("--since")
    parser.add_argument("--section",choices=["all","summary","slow","failed","repeated","spend","cache"],default="all")
    args=parser.parse_args()
    result=analyze(load(args.log,args.since))
    keys={"summary":["events"],"slow":["latency_ms","slowest"],"failed":["failures","successful_retry"],
          "repeated":["repeated_samples"],"spend":["spent_usd","unknown_cost","per_day_model","tokens"],"cache":["cache"]}
    if args.section!="all": result={k:result[k] for k in keys[args.section]}
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__": main()
