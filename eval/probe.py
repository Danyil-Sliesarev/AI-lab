import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from app.context import context, TEMPLATE_VERSION
from app.provider import build
from app.settings import Settings

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default="eval/initial.json")
    parser.add_argument("--out", default="eval/initial.e5.json")
    parser.add_argument("--provider", default="e5")
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    settings = Settings(provider=args.provider)
    provider = build(settings)
    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    results = []
    recordings = {}
    groups = {}
    for case in cases:
        req = context(case["input"]["text"])
        runs = []
        expected = case["expect"][0]["value"]
        for _ in range(args.k):
            start = perf_counter()
            got = provider.predict(req)
            ms = round(1000*(perf_counter()-start), 3)
            tokens = len(provider.model.tokenizer.encode("query: "+req.text)) if args.provider=="e5" else None
            card = provider.find_card(req,got.category) if args.provider=='e5' and got.category!='unknown' else None
            expected_card = next((e["value"] for e in case["expect"] if e["check"]=="card"), None)
            runs.append({"actual":got.category, "ok":got.category==expected, "card":card, "card_ok":card==expected_card,"ms":ms,"input_tokens":tokens,"cost_usd":0})
            recordings[req.text] = got.model_dump()
        results.append({"id":case["id"],"kind":case["kind"],"expected":expected,"runs":runs,
                        "pass_all":all(run["ok"] for run in runs)})
        group=groups.setdefault(case["kind"],{"cases":0,"pass_k":0})
        group["cases"]+=1
        group["pass_k"]+=results[-1]["pass_all"]
    report={"provider":args.provider,"model":settings.model,"template":TEMPLATE_VERSION,"k":args.k,
            "p50_ms":median(r["ms"] for case in results for r in case["runs"]),"groups":groups,"results":results}
    Path(args.out).write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding="utf-8",newline='\n')
    if args.record:
        Path("eval/recordings.json").write_text(json.dumps(recordings,indent=2,ensure_ascii=False)+'\n',encoding="utf-8",newline='\n')
    print(groups, "p50 ms:", report["p50_ms"])

if __name__=="__main__":
    main()
