import json
from pathlib import Path
from statistics import median
from time import perf_counter

from app import embeddings, index, keyword

path=Path("compare")
cases=json.loads((path/"queries.example.json").read_text(encoding="utf-8"))["запити"]
extras=[("Оплата карткою", "правила-оплата.md"),("сервісний центр Київ","сервісні-центри.md"),
        ("де відстежити відправлення","faq-доставка-і-відстеження.md"),("коли закінчується гарантія","гарантія-загальні-умови.md"),
        ("космічний телескоп",""),("що робити із бонусами після оплати","програма-лояльності-зірки.md")]
cases=(cases+[{"вид":"власний","запит":q,"очікуваний_документ":d} for q,d in extras])[:15]
(path/"queries.json").write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding="utf-8")
idx=index.load()
kw=keyword.build(idx.chunks)
rows=[]
for case in cases:
    q=case["запит"]
    filt={k:v for k,v in (case.get("фільтр") or {}).items()} if isinstance(case.get("фільтр"),dict) else {}
    started=perf_counter()
    semantic=index.search(idx,embeddings.embed_query(q),top_k=5,filters=filt)
    t1=perf_counter()-started
    started=perf_counter()
    lexical=keyword.search(kw,q,top_k=5,filters=filt)
    t2=perf_counter()-started
    rows.append(case|{"semantic":[[x.chunk.source,x.score] for x in semantic],
                      "keyword":[[x.chunk.source,x.score] for x in lexical],"ms":[1000*t1,1000*t2]})
(path/"results.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
for i,method in enumerate(("semantic","keyword")):
    labeled=[x for x in rows if x["очікуваний_документ"]]
    rank=[next((j+1 for j,(d,_) in enumerate(x[method]) if d==x["очікуваний_документ"]),0) for x in labeled]
    print(method,"hits@5",sum(j>0 for j in rank),"/",len(rank),"MRR",round(sum(1/j for j in rank if j)/len(rank),3),
          "median ms",round(median(x["ms"][i] for x in rows),3))
