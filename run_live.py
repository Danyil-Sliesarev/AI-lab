"""Живі прогони курсу. Ключ береться з локального .env, результати записуються окремо."""
import argparse
from dataclasses import asdict
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter

from dotenv import dotenv_values

ROOT=Path(__file__).resolve().parent
BASE="https://generativelanguage.googleapis.com/v1beta/openai/"

def setup(config,model,judge,phone=None):
    if not config.is_file():
        raise SystemExit("Локальний .env не знайдено.")
    settings=dotenv_values(config)
    key=(settings.get("LLM_API_KEY") or "").strip()
    if not key:
        raise SystemExit("У локальному .env немає LLM_API_KEY.")
    os.environ.update(PYTHONUTF8="1",LLM_API_KEY=key,LLM_BASE_URL=BASE,LLM_MODEL=model,LLM_PROVIDER="openai",
                      LLM_TIMEOUT="22",LLM_IDLE_TIMEOUT="16",LLM_TOTAL_TIMEOUT="38",LLM_MAX_ATTEMPTS="2",
                      LLM_BACKOFF_BASE=".3",JUDGE_BASE_URL=BASE,JUDGE_API_KEY=key,JUDGE_MODEL=judge,
                      JUDGE_TIMEOUT="17",LLM_FALLBACK="none")
    os.environ.setdefault("AI_LIVE_RATE_DB",str(ROOT/"state"/"live-rate.sqlite"))
    os.environ["PYTHONPATH"]=str(ROOT)+os.pathsep+os.getenv("PYTHONPATH","")
    if phone:
        os.environ["PR7_PHONE_IMAGE"]=str(phone.resolve())

def run_lab(n,limit):
    p=ROOT/f"pr{n}"
    os.chdir(p)
    sys.path.insert(0,str(p))
    if limit is not None:
        os.environ["AI_EVAL_LIMIT"]=str(limit)
    def read(name):
        return json.loads(Path(name).read_text(encoding="utf-8-sig"))
    def prefix(cases):
        return cases if limit is None else cases[:limit]
    reports=[]
    folder=p/("compare" if n in (3,4) else "eval")
    output=folder/("live-smoke.json" if limit is not None else "live-results.json")
    previous={}
    if output.is_file() and os.getenv("AI_LIVE_RESUME")=="1":
        previous={json.dumps(row["case"],sort_keys=True,ensure_ascii=False):row
                  for row in json.loads(output.read_text(encoding="utf-8-sig"))
                  if "error" not in row["result"] and row["result"].get("stopped") not in {"rate_limit","timeout","unavailable","auth"}}
    def record(label,operation):
        signature=json.dumps(label,sort_keys=True,ensure_ascii=False)
        if signature in previous:
            reports.append(previous[signature])
            return
        started=perf_counter()
        try:
            result=operation()
            if hasattr(result,"__dataclass_fields__"): result=asdict(result)
        except Exception as error:
            result={"error":{"kind":getattr(error,"kind",type(error).__name__)}}
        reports.append({"case":label,"seconds":perf_counter()-started,"result":result})
        output.write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding="utf-8")
        if len(reports)%5==0:
            print(f"ПР{n}: {len(reports)} завершених спроб",flush=True)
    if n in (3,4):
        llm=importlib.import_module("app.llm")
        context=Path("context.md").read_text(encoding="utf-8")
        pack=read("compare/requests.json")
        for case in prefix(pack["звернення"]):
            if n==3:
                for t,k in ((.2,500),(.8,500),(.2,220)):
                    record(case|{"temperature":t,"max_tokens":k},
                           lambda:llm.ask(case["текст"],context,temperature=t,maximum=k))
            else:
                for mode in ("vague","structured","context"):
                    record(case|{"mode":mode},lambda:llm.ask(case["текст"],[],context,mode))
        if n==4:
            for dialog in prefix(pack.get("діалоги",[])):
                history=[]
                turns=next((v for v in dialog.values() if isinstance(v,list)),[])
                for turn in turns:
                    if not isinstance(turn,str): continue
                    record({"mode":"dialog","text":turn},lambda:llm.ask(turn,history,context))
                    result=reports[-1]["result"]
                    if "result" in result:
                        history.extend(({"role":"user","content":turn},{"role":"assistant","content":result["result"]["reply"]}))
    elif n==6:
        from app import index,keyword,rag
        idx=index.load()
        kw=keyword.build(idx.chunks)
        for case in prefix(read("eval/questions.json")):
            record(case,lambda:rag.answer(case["питання"],idx,kw,case.get("фільтр") if isinstance(case.get("фільтр"),dict) else {}))
    elif n==7:
        subprocess.run([sys.executable,"run_eval.py"],check=True)
        return
    elif n in (8,9):
        from app import assistant
        from shop import service
        cases=read(f"eval/{'questions' if n==8 else 'requests'}.json")
        if n==8:
            for rounds in (4,2):
                os.environ["TOOL_MAX_ROUNDS"]=str(rounds)
                for case in prefix(cases):
                    service.reset()
                    record(case|{"round_limit":rounds},lambda:assistant.answer(case["question"], case["customer"]))
        else:
            from app import workflow
            def workflow_case(case,state):
                os.environ["RUNS_DIR"]=state
                run=workflow.start(case["text"],case["customer"])
                if run.status=="awaiting_approval":
                    run=workflow.resume(run.run_id,True,"Підтвердження у синтетичному тесті")
                return run
            for case in prefix(cases):
                for repeat in range(1,4):
                    for mode in ("workflow","agent"):
                        service.reset()
                        with tempfile.TemporaryDirectory() as work:
                            record(case|{"trial":repeat,"mode":mode},lambda:workflow_case(case,work)
                                   if mode=="workflow" else assistant.answer(case["text"],case["customer"]))
    elif n in (10,11):
        from app import drafting,gateway,samples
        samples_list=samples.all_samples()[:5]
        if limit is not None: samples_list=samples_list[:limit]
        with tempfile.TemporaryDirectory() as work:
            os.environ.update(LOG_FILE=work+"/live-log.jsonl",BUDGET_FILE=work+"/budget.sqlite",
                              CACHE_FILE=work+"/cache.sqlite",BUDGET_DAILY_USD=".15")
            def generate(sample):
                request=drafting.build_request(sample)
                start=perf_counter()
                statuses=[]
                first=[]
                def delta(text):
                    if text and not first: first.append(perf_counter()-start)
                answer=gateway.generate(request,delta,statuses.append,lambda:False)
                return asdict(answer)|{"first_fragment_s":first[0] if first else None,
                                      "statuses":statuses,"cached":getattr(answer,"cached",False),
                                      "cost":getattr(answer,"cost",None)}
            batches=(("live",samples_list),) if n==10 else (("0",samples_list*4),("1",samples_list*4))
            for enabled,batch in batches:
                os.environ["CACHE_ENABLED"]=enabled
                for sample in batch:
                    record({"id":sample["id"],"cache":enabled},lambda:generate(sample))
            log_path=Path(work)/"live-log.jsonl"
            if n==11 and log_path.exists():
                (folder/"live-log.jsonl").write_text(log_path.read_text(encoding="utf-8"),encoding="utf-8")
    elif n==12:
        with tempfile.TemporaryDirectory() as work:
            os.environ.update(BUDGET_FILE=work+"/budget.sqlite",LOG_FILE=work+"/live-log.jsonl",
                              CACHE_ENABLED="0",BUDGET_DAILY_USD=".20")
            sets=(("drafts","drafts",3,"1","baseline"),("drafts","drafts",3,"weak","weak"),
                  ("drafts","drafts",3,"2","revised"),("agent","agent",3,"1","agent"),
                  ("drafts","drafts.heldout",1,"2","heldout"))
            for target,file,k,version,label in sets:
                os.environ["PROMPT_VERSION"]=version
                case_file=f"eval/cases/{file}.json"
                args=[sys.executable,"eval/run.py","--target",target,"--cases",case_file,
                      "--k",str(k),"--label",f"live-{label}","--out",f"eval/results/live-{label}.json"]
                if limit is not None:
                    args+=["--ids",",".join(row["id"] for row in read(case_file)[:limit])]
                subprocess.run(args,check=True)
        return
    output.write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding="utf-8")
    ok=sum("error" not in row["result"] for row in reports)
    print(f"ПР{n}: {ok}/{len(reports)} відповідей записано у {output.name}",flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",type=Path,default=ROOT.parent/".env")
    parser.add_argument("--lab",type=int,required=True,choices=(3,4,6,7,8,9,10,11,12))
    parser.add_argument("--model", default="gemini-3.5-flash-lite")
    parser.add_argument("--judge", default="gemini-3-flash-preview")
    parser.add_argument("--phone",type=Path)
    parser.add_argument("--limit",type=int)
    args=parser.parse_args()
    if args.limit is not None and args.limit<1:
        parser.error("--limit має бути додатним")
    if args.lab==12 and args.model==args.judge:
        parser.error("Для судді виберіть окрему модель.")
    setup(args.config,args.model,args.judge,args.phone)
    run_lab(args.lab,args.limit)
