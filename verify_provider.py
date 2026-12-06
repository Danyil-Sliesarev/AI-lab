"""Перевірка мережевого контракту без зовнішнього виклику або ключа."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread

ROOT=Path(__file__).parent
INVOICE=json.loads((ROOT/"pr7/samples/expected.json").read_text(encoding="utf-8"))["clean/rahunok-02.png"]["fields"]
seen=set()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass

    def send(self,data,stream=False):
        self.send_response(200)
        self.send_header("Content-Type","text/event-stream" if stream else "application/json")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        assert self.path=="/v1/chat/completions"
        assert self.headers["Authorization"]=="Bearer test-fixture-not-a-key"
        incoming=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        messages=incoming["messages"]
        model=incoming["model"]
        regular={"id":"test-completion","object":"chat.completion","created":1,"model":model}
        usage={"prompt_tokens":50,"completion_tokens":12,"total_tokens":62}
        if incoming.get("stream"):
            seen.add("stream")
            chunks=[
                {"choices":[{"index":0,"delta":{"role":"assistant","content":"Чернетка. "},"finish_reason":None}]},
                {"choices":[{"index":0,"delta":{"content":"Звернення отримано."},"finish_reason":"stop"}]},
                {"choices":[],"usage":usage}]
            data="".join("data: "+json.dumps(regular|chunk|{"object":"chat.completion.chunk"},ensure_ascii=False)+"\n\n"
                         for chunk in chunks)+"data: [DONE]\n\n"
            self.send(data.encode(),stream=True)
            return
        structure=(incoming.get("response_format") or {}).get("json_schema") or {}
        title=structure.get("schema",{}).get("title","")
        message={"role":"assistant","content":"Звернення отримано."}
        finish="stop"
        if title=="SupportReply":
            seen.add("support-schema")
            message["content"]=json.dumps({"reply":"Доставка триває за правилами.","category":"delivery",
                                           "status":"answered","used_context":True,"next_question":None},ensure_ascii=False)
        elif title=="AnswerSchema":
            seen.add("rag-schema")
            assert "[1]" in messages[-1]["content"]
            message["content"]=json.dumps({"reply":"Джерело [1]","found":True,"citations":[1]},ensure_ascii=False)
        elif title=="Invoice":
            seen.add("image")
            assert messages[-1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
            message["content"]=json.dumps(INVOICE,ensure_ascii=False)
        elif title=="RequestFields":
            seen.add("workflow")
            message["content"]=json.dumps({"route":"status","order_id":"10458","product":None,"quantity":1,"reason":"not_suitable"})
        elif structure.get("name")=="verdict":
            seen.add("judge")
            criteria=json.loads(messages[-1]["content"])["rubric"]
            message["content"]=json.dumps({"criteria":[{"id":key,"passed":True,"reason":"fixture"} for key in criteria],"overall":True})
        elif incoming.get("tools") and messages[-1]["role"]!="tool":
            seen.add("tool-call")
            finish="tool_calls"
            message["content"]=None
            message["tool_calls"]=[{"id":"call_order","type":"function",
                                    "function":{"name":"get_order","arguments":'{"order_id":"10458"}'}}]
        elif incoming.get("tools"):
            seen.add("tool-result")
            assert messages[-1]["tool_call_id"]=="call_order"
            assert json.loads(messages[-1]["content"])["status"]=="ok"
            message["content"]="Замовлення 10458 у доставці."
        else:
            seen.add("text")
        self.send(json.dumps(regular|{"choices":[{"index":0,"message":message,"finish_reason":finish}],"usage":usage},
                             ensure_ascii=False).encode())

TESTS={
3:"from app.llm import ask; assert ask('Що з доставкою?', 'Правила магазину')['usage']['total_tokens']==62",
4:"from app.llm import ask; assert ask('Що з доставкою?',[],'Правила магазину')['result']['category']=='delivery'",
6:"from app import index,keyword,rag; idx=index.load(); a=rag.answer('Як повернути товар?',idx,keyword.build(idx.chunks)); assert a.found and a.sources",
7:"from app.extraction import process; from pathlib import Path; a=process(Path('samples/clean/rahunok-02.png').read_bytes()); assert a.document and a.model=='contract-test'",
8:"from app.assistant import answer; a=answer('Де моє замовлення 10458?', 'C-1001'); assert a.calls[0].status=='ok' and a.usage['total_tokens']==124",
9:"from app.workflow import start; a=start('Де моє замовлення 10458?', 'C-1001'); assert a.route=='status' and a.status=='done'",
10:"from app import gateway,drafting,samples; a=gateway.generate(drafting.build_request(samples.all_samples()[0]),lambda _:None,lambda _:None,lambda:False); assert a.text=='Чернетка. Звернення отримано.' and a.usage['total_tokens']==62",
11:"from app import gateway,drafting,samples; a=gateway.generate(drafting.build_request(samples.all_samples()[0]),lambda _:None,lambda _:None,lambda:False); assert a.usage['total_tokens']==62 and a.cost>0",
12:"import sys; sys.path.insert(0,'eval'); import judge; assert judge.evaluate({'input':{}},{'text':'Відповідь','model':'contract-test'},['grounded']).overall",
}
with tempfile.TemporaryDirectory() as work, ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
    thread=Thread(target=server.serve_forever,daemon=True)
    thread.start()
    base=f"http://127.0.0.1:{server.server_port}/v1/"
    env=os.environ | {"PYTHONUTF8":"1","LLM_PROVIDER":"openai","LLM_API_KEY":"test-fixture-not-a-key",
        "LLM_BASE_URL":base,"LLM_MODEL":"contract-test","JUDGE_BASE_URL":base,"JUDGE_MODEL":"fixture-judge",
        "JUDGE_API_KEY":"test-fixture-not-a-key","EMBEDDING_MODEL":"local-lsa","RUNS_DIR":work+"/workflow",
        "CACHE_FILE":work+"/cache.sqlite","BUDGET_FILE":work+"/budget.sqlite","LOG_FILE":work+"/log.jsonl"}
    try:
        for n,code in TESTS.items():
            subprocess.run([sys.executable,"-c",code],cwd=ROOT/f"pr{n}",env=env,check=True)
            print(f"ПР{n}: мережевий контракт OK",flush=True)
    finally:
        server.shutdown()
        thread.join()
    assert {"text","support-schema","rag-schema","image","tool-call","tool-result","workflow","stream","judge"}<=seen
