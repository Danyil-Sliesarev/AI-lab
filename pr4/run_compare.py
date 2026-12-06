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
    for mode in ("vague","structured","context"):
        try: result=llm.ask(row["текст"],[],context,mode)
        except llm.LLMError as error: result={"error":error.kind}
        rows.append(row|{"mode":mode}|result)
for dialog in cases.get("діалоги",[]):
    turns=next((v for v in dialog.values() if isinstance(v,list)),[])
    history=[]
    for turn in turns:
        if not isinstance(turn,str): continue
        result=llm.ask(turn,history,context)
        rows.append({"вид":"діалог","текст":turn}|result)
        history.extend(({"role":"user","content":turn},{"role":"assistant","content":result["result"]["reply"]}))
(root/"compare"/"results.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
print(len(rows),"results")
