"""Е5 за налаштуванням або локальна латентна семантична модель."""
import json
import os
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
from dotenv import load_dotenv

ROOT=Path(__file__).resolve().parents[1]
load_dotenv(ROOT/".env")
MODEL_NAME=os.getenv("EMBEDDING_MODEL","local-lsa")
FILE=ROOT/"index"/"lsa.npz"
ALIASES={"поверн":("поверн","грош","назад","відшкод"),"достав":("достав","посил","відправ","кур’єр","кур'єр"),
         "налашт":("налашт","підключ","з'єдн","з’єдн"),"батар":("акум","підзар","заряд","автоном"),
         "знижк":("бонус","лояль","зниж"),"наявн":("наяв","залишк","склад")}
STOP=set("я у в на і з за до про це що коли як для чи де не є та по від мене мені скільки мій моя свої".split())

def tokens(text,expand=False):
    words=[t for t in re.findall(r"[\w]+(?:-[\w]+)*",text.casefold()) if t not in STOP and len(t)>1]
    result=[w if "-" in w or any(c.isdigit() for c in w) else w[:5] for w in words]
    if expand:
        result += [k for k,values in ALIASES.items() if any(any(w.startswith(v) for v in values) for w in words)]
    return result

@lru_cache(maxsize=1)
def get_model():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(MODEL_NAME)

def _matrix(texts,vocab):
    counts=np.zeros((len(texts),len(vocab)),dtype=np.float32)
    for i,text in enumerate(texts):
        for token in tokens(text,True):
            if token in vocab:
                counts[i,vocab[token]]+=1
    return np.log1p(counts)

def embed_passages(texts):
    if MODEL_NAME!="local-lsa":
        return np.asarray(get_model().encode(["passage: "+s for s in texts],normalize_embeddings=True))
    vocab={token:i for i,token in enumerate(sorted(set(t for s in texts for t in tokens(s,True))))}
    matrix=_matrix(texts,vocab)
    weights=np.log((len(texts)+1)/(1+(matrix>0).sum(axis=0)))+1
    matrix=matrix*weights
    _, singular, vectors=np.linalg.svd(matrix,full_matrices=False)
    rank=min(40,max(1,len(singular)//2))
    basis=vectors[:rank].T
    FILE.parent.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(FILE,vocab=json.dumps(vocab,ensure_ascii=False),weights=weights,basis=basis)
    return matrix@basis

def embed_query(text):
    if MODEL_NAME!="local-lsa":
        return np.asarray(get_model().encode("query: "+text,normalize_embeddings=True))
    with np.load(FILE,allow_pickle=False) as model:
        vocab=json.loads(str(model["vocab"]))
        return (_matrix([text],vocab)*model["weights"] @ model["basis"])[0]
