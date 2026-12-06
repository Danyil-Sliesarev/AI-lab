"""Окремі виміри для правил і розпізнавання; еталон не є відповіддю моделі."""
from dataclasses import asdict
import json
import os
from pathlib import Path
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
expected["own/"+generated.name]=expected["clean/rahunok-02.png"]|{"variant":"own-blur"}
rows=[]
for side in ("1600","1200"):
    os.environ["IMAGE_MAX_SIDE"]=side
    for name,case in expected.items():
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
                values=ans.document or {}
                comparisons={}
                for key,want in doc.items():
                    got=values.get(key)
                    comparisons[key]="correct" if got==want else "missing" if got is None else "invented" if want is None else "error"
                result["actual"]=asdict(ans)
                result["fields"]=comparisons
                result["silent_error"]=ans.decision=="auto" and any(v in {"error","invented"} for v in comparisons.values())
            except provider.LLMError as error:
                result["model_error"]=error.kind
        rows.append(result)
(root/"eval"/"results.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
print("Окремих перевірок",len(rows),"живе розпізнавання",provider.active())
