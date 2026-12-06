import json
from pathlib import Path
from app import llm

root=Path(__file__).parent
sample=root/"compare"/"requests.example.json"
cases=json.loads(sample.read_text(encoding="utf-8"))
cases["звернення"].append({"вид":"власне","текст":"Замовлення на 2200 грн. Чи буде доставка безкоштовною?"})
cases["звернення"]=cases["звернення"][:7]
(root/"compare"/"requests.json").write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding="utf-8")
context=(root/"context.md").read_text(encoding="utf-8")
rows=[]
for row in cases["звернення"]:
    for temperature,maximum in [(.2,500),(.8,500),(.2,220)]:
        try: result=llm.ask(row["текст"],context,temperature=temperature,maximum=maximum)
        except llm.LLMError as error: result={"error":error.kind}
        rows.append(row|{"temperature":temperature,"max_tokens":maximum}|result)
(root/"compare"/"results.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
print(len(rows),"results")
