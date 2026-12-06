"""Короткі HTTP-перевірки, кожен застосунок у власному процесі."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

CHECKS = {
3: """assert c.post('/api/ask',json={'question':'Що з доставкою?'}).json()['answer']
assert c.post('/api/ask',json={'question':' '}).status_code==400""",
4: """assert c.post('/api/chat',json={'message':'Як повернути товар?'}).json()['result']['reply']
assert c.post('/api/chat',json={'message':'питання','history':[{'role':'system','content':'test'}]}).status_code==422""",
5: """p=c.post('/api/search',json={'query':'помилка E3'}); assert p.status_code==200
assert p.json()['semantic'][0]['source']=='інструкція-робот-пилосос-сіріус-r10.md'""",
6: """p=c.post('/api/ask',json={'question':'Як повернути товар?'})
assert p.status_code==200
assert c.post('/api/ask',json={'question':' '}).status_code==400""",
7: """assert len(c.get('/api/samples').json()['clean'])==9
assert c.post('/api/extract',files={'image':('bad.png',b'text','image/png')}).status_code==400""",
8: """good=c.post('/api/ask',json={'question':'Де моє замовлення 10458?','customer_id':'C-1001'})
assert good.status_code==200 and good.json()['calls'][0]['status']=='ok'
foreign=c.post('/api/ask',json={'question':'Де замовлення 10458?','customer_id':'C-1002'})
assert foreign.json()['calls'][0]['reason']=='ownership'
assert c.post('/api/ask',json={'question':' ','customer_id':'C-1001'}).status_code==400""",
9: """assert c.get('/api/runs/unknown').status_code==404
r=c.post('/api/requests',json={'text':'Хочу повернути робот-пилосос із замовлення 10412','customer_id':'C-1003'})
assert r.status_code==200 and r.json()['status']=='awaiting_approval', r.text
run='/api/runs/'+r.json()['run_id']
assert c.get(run).json()['status']=='awaiting_approval'
p=c.post(run+'/decision',json={'approve':True})
assert p.status_code==200 and p.json()['status']=='done', p.text
p2=c.post(run+'/decision',json={'approve':True})
assert p2.json()['data']['action_result']==p.json()['data']['action_result']""",
10: """assert c.post('/api/drafts',json={'request_id':'unknown'}).status_code==404
d=c.post('/api/drafts',json={'request_id':'d01'}); assert d.status_code==202, d.text
path='/api/drafts/'+d.json()['draft_id']
stream=c.get(path+'/events').text
assert 'event: done' in stream
assert c.get(path).json()['status']=='done'""",
11: """assert c.get('/api/usage').status_code==200
d=c.post('/api/drafts',json={'request_id':'d01'}); assert d.status_code==202, d.text
assert 'event: done' in c.get('/api/drafts/'+d.json()['draft_id']+'/events').text
repeat=c.post('/api/drafts',json={'request_id':'d01'}).json()
path='/api/drafts/'+repeat['draft_id']
assert 'event: done' in c.get(path+'/events').text
assert c.get(path).json()['cached'] is True""",
}
ROOT=Path(__file__).parent
PRELUDE="""from app.main import app
from fastapi.testclient import TestClient
with TestClient(app) as c:
 assert c.get('/').status_code==200
"""
with tempfile.TemporaryDirectory() as work:
    env=os.environ | {"PYTHONUTF8":"1","LLM_PROVIDER":"mock","EMBEDDING_MODEL":"local-lsa",
        "RUNS_DIR":work+"/workflow","CACHE_FILE":work+"/cache.sqlite","BUDGET_FILE":work+"/budget.sqlite",
        "LOG_FILE":work+"/app.jsonl","MOCK_FIRST_DELAY_MS":"1","MOCK_DELAY_MS":"0"}
    for n,tests in CHECKS.items():
        cmd=PRELUDE+"\n".join(" "+line for line in tests.splitlines())
        subprocess.run([sys.executable,"-c",cmd],cwd=ROOT/f"pr{n}",env=env,check=True)
        print(f"ПР{n}: HTTP OK",flush=True)
