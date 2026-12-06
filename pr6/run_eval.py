import json
from pathlib import Path
from dataclasses import asdict

from app import index,keyword,rag

path=Path("eval")
data=json.loads((path/"questions.example.json").read_text(encoding="utf-8"))
questions=data["питання"]
for title,q,docs,fact in [
    ("власне","Які існують способи оплати?",["правила-оплата.md"],"картка"),
    ("поза базою","Який прогноз погоди на Марсі?",[],""),
    ("власне","Скільки днів є для повернення невикористаних навушників?",["правила-повернення.md"],"14")]:
    questions.append({"вид":title,"питання":q,"очікувані_документи":docs,
                      "очікувана_відповідь":fact,"очікується_відповідь":bool(docs)})
questions=questions[:15]
idx=index.load()
kw=keyword.build(idx.chunks)
results=[]
for case in questions:
    filters=case.get("фільтр") if isinstance(case.get("фільтр"),dict) else {}
    ans=rag.answer(case["питання"],idx,kw,filters)
    expected=set(case["очікувані_документи"])
    seen={hit.chunk.source for hit in ans.retrieved}
    results.append(case|{"retrieval_missing":sorted(expected-seen),"answerability_ok":ans.found==case["очікується_відповідь"],
                         "received":asdict(ans)})
(path/"questions.json").write_text(json.dumps(questions,ensure_ascii=False,indent=2),encoding="utf-8")
(path/"results.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
print("Випадки",len(results),"відповідь/відмова",sum(x["answerability_ok"] for x in results),
      "з усіма джерелами",sum(not x["retrieval_missing"] for x in results))
