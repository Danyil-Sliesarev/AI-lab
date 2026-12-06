"""Підготовка і контроль розбору рахунків. Еталон не передається моделі."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from decimal import Decimal
import json
import os
from pathlib import Path
import shutil
import unicodedata

from PIL import Image,ImageFilter
from app import extraction, images, provider, rules, schema

root=Path(__file__).parent
sample=root/"samples"
expected=json.loads((sample/"expected.json").read_text(encoding="utf-8"))
own=sample/"own"
own.mkdir(exist_ok=True)
generated=own/"rahunok-02-own-blur.jpg"
with Image.open(sample/"clean"/"rahunok-02.png") as img:
    img.convert("RGB").filter(ImageFilter.GaussianBlur(2)).save(generated,quality=55)
template=expected["clean/rahunok-02.png"]
expected["own/"+generated.name]=template|{"variant":"own-blur"}
if filename:=os.getenv("PR7_PHONE_IMAGE"):
    path=Path(filename)
    if path.suffix.lower() not in (".jpg",".jpeg",".png",".webp"):
        raise ValueError("Фото повинне мати формат JPEG, PNG або WebP.")
    # Власний знімок залишається в ігнорованій папці і не потрапляє в Git.
    local=own/("phone-invoice-58"+path.suffix.lower())
    if path.resolve()!=local.resolve(): shutil.copyfile(path,local)
    expected["own/"+local.name]=template|{"variant":"own-phone"}

def flatten(value,prefix=""):
    if isinstance(value,dict):
        return {key:leaf for name,item in value.items() for key,leaf in flatten(item,f"{prefix}.{name}" if prefix else name).items()}
    if isinstance(value,list):
        return {key:leaf for i,item in enumerate(value) for key,leaf in flatten(item,f"{prefix}.{i}").items()}
    return {prefix:value}

def normalize(key,value):
    if value is None: return None
    leaf=key.rsplit(".",1)[-1]
    if leaf in ("price","amount","quantity","total","vat","total_without_vat"):
        return Decimal(str(value).replace(" ","").replace(",","."))
    text=unicodedata.normalize("NFKC",str(value))
    if leaf in ("code","iban"): return rules.normalize_id(text)
    text=text.replace("’","ʼ").replace("'", "ʼ").replace("×","x").replace("–","-").replace("—","-")
    return " ".join(text.casefold().split())

def evaluate_file(entry):
    name,case=entry
    content=(sample/name).read_bytes()
    prep=images.prepare(content)
    fields=case["fields"]
    if fields.get("document_type")!="рахунок": fields=fields|{"document_type":"інший"}
    doc=schema.validate(json.dumps(fields,ensure_ascii=False))
    issues=rules.check(doc)
    decision,_=extraction.decide(doc,issues)
    result={"file":name,"side":side,"variant":case["variant"],"original":prep.original,"sent":prep.sent,
            "fixture_check":decision,"expected_decision":case["expected_decision"],"issues":[asdict(i) for i in issues]}
    if provider.active():
        try:
            ans=extraction.process(content)
            wanted=flatten(doc)
            got=flatten(ans.document or {})
            comparisons={}
            for key in sorted(wanted.keys() | got.keys()):
                if key.startswith("uncertain"): continue
                actual,target=normalize(key,got.get(key)),normalize(key,wanted.get(key))
                comparisons[key]="correct" if actual==target else "missing" if actual is None else "invented" if target is None else "error"
            result["actual"]=asdict(ans)
            result["fields"]=comparisons
            result["decision_ok"]=ans.decision==case["expected_decision"]
            result["silent_error"]=ans.decision=="auto" and any(v in {"error","invented"} for v in comparisons.values())
        except provider.LLMError as error:
            result["model_error"]=error.kind
    return result

target=root/"eval"/("results.live.json" if provider.active() else "results.json")
existing={}
if target.exists() and provider.active():
    existing={(r["file"],r["side"]):r for r in json.loads(target.read_text(encoding="utf-8-sig")) if r.get("actual")}
rows=[]
pairs=list(expected.items())
if os.getenv("AI_EVAL_LIMIT"):
    count=max(1,int(os.environ["AI_EVAL_LIMIT"]))
    prioritized=sorted(pairs,key=lambda p:not (p[1]["variant"]=="own-phone"))
    pairs=prioritized[:count]
for side in ("1600","1200"):
    os.environ["IMAGE_MAX_SIDE"]=side
    with ThreadPoolExecutor(max_workers=2 if provider.active() else 1) as pool:
        for row in pool.map(lambda entry: existing.get((entry[0],side)) or evaluate_file(entry),pairs):
            rows.append(row)
            target.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
            if len(rows)%10==0: print("Перевірено",len(rows),flush=True)
target.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
errors=sum("model_error" in r for r in rows)
print("Перевірок",len(rows),"живих результатів",sum("actual" in r for r in rows),"помилок API",errors)
