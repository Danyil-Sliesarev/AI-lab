import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from app import budget,drafting,gateway,samples
from app.providers.base import ProviderError

results=[]
sequence=(samples.all_samples()[:5])*4
for enabled in ("0","1"):
    with TemporaryDirectory() as work:
        os.environ.update(CACHE_ENABLED=enabled,CACHE_FILE=work+"/cache.sqlite",BUDGET_FILE=work+"/budget.sqlite",
                          LOG_FILE=work+"/calls.jsonl",BUDGET_DAILY_USD="1",LLM_PROVIDER="mock",
                          MOCK_FIRST_DELAY_MS="12",MOCK_DELAY_MS="2")
        rows=[]
        for count,sample in enumerate(sequence,1):
            request=drafting.build_request(sample)
            request.metadata["trace_id"]=f"run-{enabled}-{count}"
            start=perf_counter()
            result=gateway.generate(request,lambda _:None,lambda _:None,lambda:False)
            rows.append({"id":sample["id"],"elapsed":perf_counter()-start,"cached":result.cached,"cost":result.cost})
        observed=[json.loads(line) for line in Path(os.environ["LOG_FILE"]).read_text(encoding="utf-8").splitlines()]
        results.append({"cache_enabled":enabled=="1","calls":observed,"rows":rows,"budget":budget.status()})
        os.environ["BUDGET_DAILY_USD"]="0.00000001"
        fresh=drafting.build_request(sequence[0])
        fresh.metadata["fresh"]=True
        try: gateway.generate(fresh,lambda _:None,lambda _:None,lambda:False)
        except ProviderError as error: assert error.kind=="budget_exceeded"
        else: raise AssertionError("Бюджет не заблокував платний виклик.")
assert sum(x["cached"] for x in results[1]["rows"])==15
Path("eval/comparison.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
for batch in results:
    print(batch["cache_enabled"],sum(r["cached"] for r in batch["rows"]),batch["budget"]["spent_usd"])
