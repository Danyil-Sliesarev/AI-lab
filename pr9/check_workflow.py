import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

def run(code,env):
    output=subprocess.check_output([sys.executable,"-c",code],env=env,encoding="utf-8")
    return json.loads(output)

with tempfile.TemporaryDirectory() as state:
    env=os.environ | {"PYTHONUTF8":"1","RUNS_DIR":state,"LLM_PROVIDER":"mock"}
    start="""import json
from app import workflow
r=workflow.start("Хочу повернути робот-пилосос із замовлення 10412","C-1003")
print(json.dumps({"id":r.run_id,"status":r.status}))"""
    opened=run(start,env)
    assert opened["status"]=="awaiting_approval"
    finish=f"""import json
from app import workflow,store
rid={opened["id"]!r}
before=store.load(rid)
after=workflow.resume(rid,True)
same=workflow.resume(rid,True)
assert after.data==same.data
print(json.dumps({{"before":before.status,"after":after.status,"result":after.data["action_result"]}}))"""
    completed=run(finish,env)
    assert completed["before"]=="awaiting_approval" and completed["after"]=="done"
    again=run(start,env)
    repeated=run(finish.replace(opened["id"],again["id"]),env)
    assert repeated["result"]==completed["result"]
    small=run(start,env|{"WORKFLOW_TOKEN_BUDGET":"1"})
    assert small["status"]=="stopped"
    failing=run(start,env|{"SHOP_FAILURE_RATE":"1"})
    assert failing["status"]=="failed"
Path("eval/restart.json").write_text(json.dumps({"opened":opened,"after_restart":completed,"repeated":repeated,
    "budget":small["status"],"service_unavailable":failing["status"]},ensure_ascii=False,indent=2),encoding="utf-8")
print("Workflow: restart, repeated approval and request, budget, unavailable service OK")
