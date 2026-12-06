from dataclasses import asdict,dataclass,field
import json
import os
from pathlib import Path

from dotenv import load_dotenv
import numpy as np

from .documents import Chunk

load_dotenv(Path(__file__).resolve().parents[1]/".env")
INDEX_DIR=Path(__file__).resolve().parents[1]/"index"
DEFAULT_TOP_K=int(os.getenv("SEARCH_TOP_K","5"))
SIMILARITY_THRESHOLD=float(os.environ["SIMILARITY_THRESHOLD"]) if os.getenv("SIMILARITY_THRESHOLD") else None

@dataclass
class Hit:
    chunk: Chunk
    score: float

@dataclass
class SearchIndex:
    chunks: list[Chunk]
    vectors: np.ndarray
    model_name: str
    extra: dict=field(default_factory=dict)

    def __len__(self):
        return len(self.chunks)

def build(chunks,vectors,model_name):
    array=np.asarray(vectors,dtype=np.float32)
    if array.ndim!=2 or len(array)!=len(chunks) or not np.isfinite(array).all():
        raise ValueError("Некоректна матриця індексу.")
    norms=np.linalg.norm(array,axis=1,keepdims=True)
    return SearchIndex(chunks,array/np.where(norms==0,1,norms),model_name)

def save(index,path=INDEX_DIR):
    path.mkdir(parents=True,exist_ok=True)
    meta={"model":index.model_name,"chunks":[asdict(ch) for ch in index.chunks]}
    np.savez_compressed(path/"vectors.npz",vectors=index.vectors,meta=json.dumps(meta,ensure_ascii=False))

def load(path=INDEX_DIR):
    from .embeddings import MODEL_NAME
    with np.load(path/"vectors.npz",allow_pickle=False) as saved:
        meta=json.loads(str(saved["meta"]))
        if meta["model"]!=MODEL_NAME:
            raise ValueError("Модель змінено. Перебудуйте індекс командою py ingest.py.")
        return build([Chunk(**c) for c in meta["chunks"]],saved["vectors"],meta["model"])

def matches(chunk,filters):
    return all(not value or str(chunk.metadata.get(key,"")).casefold()==str(value).casefold()
               for key,value in (filters or {}).items())

def search(index,query_vector,top_k=DEFAULT_TOP_K,filters=None,threshold=SIMILARITY_THRESHOLD):
    top_k=max(0,min(top_k,30))
    if top_k==0: return []
    norm=np.linalg.norm(query_vector)
    if not norm or not np.isfinite(norm): return []
    scores=index.vectors@(query_vector/norm)
    found=[]
    seen=set()
    for i in np.argsort(-scores,kind="stable"):
        chunk=index.chunks[i]
        score=float(scores[i])
        if (threshold is not None and score<threshold) or score<=0 or chunk.source in seen or not matches(chunk,filters):
            continue
        found.append(Hit(chunk,score))
        seen.add(chunk.source)
        if len(found)==top_k: break
    return found
