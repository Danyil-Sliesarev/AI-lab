import os
from dataclasses import dataclass

from . import embeddings
from .index import Hit, search
from .provider import estimate

@dataclass
class Source:
    ref: int
    chunk: object
    score: float

def retrieve(query,index,keyword_index,filters=None):
    filters={k:v for k,v in (filters or {}).items() if k in ("category","product")}
    filters.update(audience="клієнти",status="чинний")
    threshold=float(os.getenv("SIMILARITY_THRESHOLD") or "0.36")
    return search(index,embeddings.embed_query(query),top_k=8,filters=filters,threshold=threshold)

def build_context(hits,budget=None):
    if budget is None: budget=int(os.getenv("RAG_CONTEXT_BUDGET","1500"))
    blocks=[]
    sources=[]
    for hit in hits:
        num=len(sources)+1
        segment=f"[{num}] {hit.chunk.source}; {hit.chunk.metadata.get('updated','')}\n{hit.chunk.text}"
        cost=estimate(segment)+2
        if cost>budget: continue
        blocks.append(segment)
        sources.append(Source(num,hit.chunk,hit.score))
        budget-=cost
        if len(sources)>=int(os.getenv("RAG_CONTEXT_CHUNKS","4")): break
    return "\n\n".join(blocks),sources
