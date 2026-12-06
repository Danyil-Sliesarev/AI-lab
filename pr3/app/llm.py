import json
from time import perf_counter

from . import provider
from .offline import reply

LLMError=provider.LLMError
get_client=provider.get_client

def build_messages(question,context):
    return [{"role":"system","content":provider.SYSTEM},
            {"role":"user","content":json.dumps({"rules":context,"question":question},ensure_ascii=False)}]

def ask(question,context, *, temperature=None, maximum=None):
    question=provider.validate_question(question)
    if provider.active():
        ans=provider.call(build_messages(question,context),temperature=temperature,maximum=maximum)
        return {"answer":ans["text"],"model":ans["model"],"elapsed":ans["elapsed"],"usage":ans["usage"]}
    started=perf_counter()
    return {"answer":reply(question,context),"model":"local-rules","elapsed":perf_counter()-started,"usage":None}
