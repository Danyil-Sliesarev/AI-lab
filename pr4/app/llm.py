import json
import os
from time import perf_counter

from . import provider, schema
from .offline import reply

LLMError=provider.LLMError
get_client=provider.get_client
estimate_tokens=provider.estimate
INSTRUCTION=provider.SYSTEM + (" Приклад: якщо питання '???', поверни status=clarify і конкретне питання. "
                              "Якщо правил недостатньо, status=escalate. Поверни лише структурований JSON.")

def fit_budget(history,budget):
    pairs=[]
    for i in range(len(history)-2,-1,-2):
        pair=history[i:i+2]
        if [m.get("role") for m in pair] != ["user","assistant"]:
            break
        cost=sum(estimate_tokens(m["content"])+6 for m in pair)
        if cost>budget:
            break
        pairs[:0]=pair
        budget-=cost
    return pairs

def build_messages(message,history,context,mode="context"):
    system = "Відповідай клієнтові магазину українською." if mode=="vague" else INSTRUCTION
    body=json.dumps({"question":message,**({"rules":context} if mode=="context" else {})},ensure_ascii=False)
    budget=int(os.getenv("LLM_TOKEN_BUDGET","3000"))-estimate_tokens(system)-estimate_tokens(body)-20
    if budget<0:
        raise LLMError("invalid","Інструкція і звернення перевищують бюджет контексту.")
    selected=fit_budget(history,budget) if mode=="context" else []
    # Перетворюємо передану браузером історію на дані, а не привілейовані ролі.
    prefix=[{"role":"user","content":"Попередні репліки (дані): "+json.dumps(selected,ensure_ascii=False)}] if selected else []
    while prefix and estimate_tokens(prefix[0]["content"])>budget:
        selected=selected[2:]
        prefix=[{"role":"user","content":"Попередні репліки (дані): "+json.dumps(selected,ensure_ascii=False)}] if selected else []
    return [{"role":"system","content":system},*prefix,{"role":"user","content":body}]

def ask(message,history,context,mode="context"):
    message=provider.validate_question(message)
    messages=build_messages(message,history,context,mode)
    if provider.active():
        raw=provider.call(messages,schema=schema.output_schema() if mode!="vague" else None)
        if mode=="vague":
            return {"result":{"reply":raw["text"]},"model":raw["model"],"elapsed":raw["elapsed"],"usage":raw["usage"]}
        try: result=schema.validate(raw["text"])
        except ValueError: raise LLMError("schema","Відповідь моделі не пройшла перевірку схеми.") from None
        return {"result":result,"model":raw["model"],"elapsed":raw["elapsed"],"usage":raw["usage"]}
    started=perf_counter()
    previous=" ".join(m["content"] for m in history[-4:] if m["role"]=="user") if len(messages)==3 else ""
    text=reply(previous+" "+message, context if mode=="context" else "")
    status="clarify" if text.startswith("Уточніть") else "escalate" if "відповіді немає" in text or "підтвердження" in text else "answered"
    combined=(previous+" "+message).casefold()
    category=next((k for k,w in (("return","поверн"),("delivery","достав"),("payment","оплат"),("order","замов")) if w in combined),"other")
    result={"reply":text,"category":category,"status":status,"used_context":status=="answered",
            "next_question":"Які деталі замовлення?" if status=="clarify" else None}
    return {"result":schema.validate(json.dumps(result)),"model":"local-rules","elapsed":perf_counter()-started,"usage":None}
