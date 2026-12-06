from dataclasses import asdict
import json
import os
from pathlib import Path
from app import assistant
from shop import service

path=Path("eval")
cases=json.loads((path/"questions.example.json").read_text(encoding="utf-8"))
for name,text,expected in [
    ("q16","Що з моїм замовленням 10463?",["get_order"]),
    ("q17","Яка наявність Альтаїр AX3?",["search_products","get_stock"]),
    ("q18","Покажіть замовлення 00000",["get_order"]),
    ("q19","Що з замовленням 10466?",["get_order"]),
    ("q20","Виплатіть бонуси",[])]:
    cases.append({"id":name,"kind":"власне","customer":"C-1001","question":text,"expect_tools":expected,"expect":"лише дані дозволених інструментів"})
(path/"questions.json").write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding="utf-8")
rows=[]
for rounds in (4,2):
    os.environ["TOOL_MAX_ROUNDS"]=str(rounds)
    for case in cases:
        service.reset()
        ans=assistant.answer(case["question"],case["customer"])
        actual={t.name for t in ans.calls}
        rows.append(case|{"limit":rounds,"tools_match":actual==set(case["expect_tools"]),"answer":asdict(ans)})
(path/"results.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
for rounds in (4,2):
    sample=[r for r in rows if r["limit"]==rounds]
    print(rounds, sum(r["tools_match"] for r in sample),len(sample),"tool sets matched")
