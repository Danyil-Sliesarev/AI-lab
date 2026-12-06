import json
import os
import tempfile
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from app import assistant,store,workflow
from shop import service
p=Path("eval")
cases=json.loads((p/"requests.example.json").read_text(encoding="utf-8"))
for i,text,route in [(18,"Де замовлення 10458?","status"),(19,"Скасуйте замовлення 99999","cancel"),
                     (20,"Хочу повернути товар, номер не пам’ятаю","return")]:
    cases.append({"id":f"r{i:02}","kind":"власне","customer":"C-1001","text":text,"expect_route":route,"expect_action":None})
rows=[]
for case in cases:
    for mode in ("workflow","agent"):
        for iteration in range(3):
            service.reset()
            begin=perf_counter()
            with tempfile.TemporaryDirectory() as work:
                os.environ["RUNS_DIR"]=work
                if mode=="workflow":
                    run=workflow.start(case["text"],case["customer"])
                    waits=run.status=="awaiting_approval"
                    if waits:
                        assert store.load(run.run_id).status=="awaiting_approval"
                        run=workflow.resume(run.run_id,True,"Перевірено в контрольному тесті")
                        assert workflow.resume(run.run_id,True).status==run.status
                    output=asdict(run)
                    output["waited_for_operator"]=waits
                else:
                    output=asdict(assistant.answer(case["text"],case["customer"]))
                rows.append({"case":case,"mode":mode,"trial":iteration+1,"duration":perf_counter()-begin,"result":output,
                             "shop_returns":service.list_returns()})
(p/"requests.json").write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding="utf-8")
(p/"results.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
print("Сценарії",len(cases),"прогонів",len(rows))
