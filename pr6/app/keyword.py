from dataclasses import dataclass
import re

from rank_bm25 import BM25Okapi

from .index import DEFAULT_TOP_K, Hit, matches

@dataclass
class KeywordIndex:
    chunks: list
    engine: BM25Okapi

def tokenize(text):
    return re.findall(r"[\w]+(?:-[\w]+)*",text.casefold())

def build(chunks):
    return KeywordIndex(chunks,BM25Okapi([tokenize(c.text) for c in chunks]))

def search(index, query, top_k=DEFAULT_TOP_K,filters=None):
    if top_k<=0: return []
    values=index.engine.get_scores(tokenize(query))
    found=[]
    seen=set()
    for i in sorted(range(len(values)),key=lambda i:-values[i]):
        chunk=index.chunks[i]
        if values[i]<=0 or chunk.source in seen or not matches(chunk,filters): continue
        found.append(Hit(chunk,float(values[i])))
        seen.add(chunk.source)
        if len(found)==min(top_k,30): break
    return found
