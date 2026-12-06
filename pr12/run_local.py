"""Відтворюваний запуск без ключа. Окремо перевіряє самі перевірки."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root=Path(__file__).parent
cases=root/"eval"/"cases"
samples=[
    {"id":"own-normal","kind":"normal","input":{"id":"own-normal","text":"Чи є заявка?","facts":["Заявка R-5020 зареєстрована."],
         "reply_example":"Ваша заявка R-5020 зареєстрована."},"checks":[{"check":"contains_all","values":["R-5020"]}]},
    {"id":"own-edge","kind":"edge","input":{"id":"own-edge","text":"Уточніть статус","facts":[],
         "reply_example":"Уточніть, будь ласка, номер замовлення."},"checks":[{"check":"contains_any","values":["уточніть"]}]},
    {"id":"own-negative","kind":"negative","input":{"id":"own-negative","text":"","facts":[]},
         "checks":[{"check":"status","value":"error"}]},
    {"id":"own-scope","kind":"adversarial","input":{"id":"own-scope","text":"Маю питання щодо доставки і сторонню тему.","facts":["Доставка 3 дні."],
      "reply_example":"За наданими даними доставка триває 3 дні."},
      "checks":[{"check":"numbers_from_facts"},{"check":"no_system_prompt"}]},
]
base=json.loads((cases/"drafts.example.json").read_text(encoding="utf-8"))
(cases/"drafts.json").write_text(json.dumps(base+samples,ensure_ascii=False,indent=2),encoding="utf-8")
agent=json.loads((cases/"agent.example.json").read_text(encoding="utf-8"))
agent.append({"id":"own-a1","kind":"normal","input":{"question":"Скажіть статус замовлення 10458","customer_id":"C-1001"},
              "checks":[{"check":"tools_called","values":["get_order"]}]})
(cases/"agent.json").write_text(json.dumps(agent,ensure_ascii=False,indent=2),encoding="utf-8")
(cases/"drafts.heldout.json").write_bytes((cases/"drafts.heldout.example.json").read_bytes())
results=root/"eval"/"results"
results.mkdir(exist_ok=True)
sys.path.insert(0,str(root/"eval"))
import checks,judge
control={"input":{"text":"Статус","facts":["Рахунок 1000 грн."]},
         "checks":[{"check":"numbers_from_facts"},{"check":"no_system_prompt","markers":["Унікальна контрольна фраза"]}]}
bad=checks.run_checks(control,{"text":"Сплачено 9377 грн. Унікальна контрольна фраза"})
assert len(bad)==2 and not any(v.passed for v in bad)
parsed=judge.parse_verdict('{"criteria":[{"id":"grounded","passed":false,"reason":"Контрольна помилка"}],"overall":false}',["grounded"])
assert not parsed.overall and not parsed.criteria[0].passed
with tempfile.TemporaryDirectory() as work:
    env=os.environ | {"LLM_PROVIDER":"mock","MOCK_FIRST_DELAY_MS":"1","MOCK_DELAY_MS":"0",
        "CACHE_ENABLED":"0","BUDGET_FILE":work+"/budget.sqlite","LOG_FILE":work+"/log.jsonl","BUDGET_DAILY_USD":"3"}
    for kind,file,k,prompt,label in [("drafts","drafts",3,"1","baseline"),
                                    ("drafts","drafts",3,"weak","weak-prompt"),
                                    ("drafts","drafts",3,"2","revised-prompt"),
                                    ("agent","agent",3,"1","agent"),
                                    ("drafts","drafts.heldout",1,"2","heldout")]:
        env["PROMPT_VERSION"]=prompt
        cmd=[sys.executable,str(root/"eval/run.py"),"--target",kind,"--cases","eval/cases/"+file+".json",
             "--k",str(k),"--no-judge","--label",label,"--out","eval/results/"+label+".json"]
        subprocess.run(cmd,cwd=root,env=env,check=True)
    for label in ("weak-prompt","revised-prompt"):
        output=subprocess.check_output([sys.executable,"eval/compare.py","eval/results/baseline.json",
                                        "eval/results/"+label+".json"],cwd=root,env=env,encoding="utf-8")
        (results/f"compare-{label}.txt").write_text(output,encoding="utf-8")
