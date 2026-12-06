"""Цикл моделі з інструментами і локальний сценарій для перевірки."""
import json
import os
import re
from dataclasses import asdict,dataclass,field
from time import perf_counter

from . import llm,provider,tools

@dataclass
class ToolTrace:
    round: int
    name: str
    arguments: str
    status: str
    reason: str | None=None
    result: dict | list | str | None=None
    elapsed: float | None=None

@dataclass
class Answer:
    text: str
    calls: list[ToolTrace]=field(default_factory=list)
    rounds: int=0
    stopped: str="answer"
    model: str | None=None
    elapsed: dict=field(default_factory=dict)
    usage: dict | None=None

def order_number(question):
    match=re.search(r"(?<!\d)(?:\d{2}\s+\d{3}|\d{5})(?!\d)",question)
    return re.sub(r"\s+","",match.group()) if match else None

def answer(question,customer_id):
    question=provider.validate_question(question)
    result=Answer("")
    started=perf_counter()
    max_rounds=max(1,min(10,int(os.getenv("TOOL_MAX_ROUNDS","4"))))
    write=bool(re.search(r"(оформ|хочу|прошу|потрібно).{0,32}поверн|поверн.{0,30}оформ",question.casefold())) and "гроші" not in question.casefold()
    writes=set()
    def execute(name,args,round_number):
        tick=perf_counter()
        if name=="create_return" and writes:
            response=tools.ToolResult("rejected",reason="one_return_per_request")
        else:
            response=tools.call(name,args,tools.Context(customer_id),allow_write=write)
            if name=="create_return" and response.status=="ok": writes.add(args)
        result.calls.append(ToolTrace(round_number,name,args,response.status,response.reason,response.content,perf_counter()-tick))
        return response

    if not provider.active():
        result.model="local-planner"
        result.text=local_answer(question,execute,max_rounds)
        result.rounds=max((call.round for call in result.calls),default=0)
        if result.text=="Досягнуто межі звернень.": result.stopped="limit"
    else:
        messages=llm.build_messages(question)
        usage={}
        for count in range(1,max_rounds+1):
            result.rounds=count
            try: response=llm.chat(messages,tools.specs())
            except provider.LLMError as error:
                result.stopped=error.kind
                result.text=str(error)
                break
            result.model=response["model"]
            for key,val in (response["usage"] or {}).items():
                if isinstance(val,int): usage[key]=usage.get(key,0)+val
            msg=response["message"]
            calls=msg.get("tool_calls",[])
            if not calls:
                result.text=response["text"] or "Передаємо питання оператору."
                break
            assistant_msg={"role":"assistant","content":msg.get("content"),
                           "tool_calls":[{"id":c["id"],"type":"function","function":c["function"]} for c in calls]}
            messages.append(assistant_msg)
            for i,c in enumerate(calls):
                fun=c["function"]
                item=execute(fun["name"],fun["arguments"],count) if i<8 else tools.ToolResult("rejected",reason="tool_limit")
                messages.append({"role":"tool","tool_call_id":c["id"],"content":json.dumps(asdict(item),ensure_ascii=False)})
        else:
            result.stopped="limit"
            result.text="Досягнуто межі звернень. Зверніться до оператора."
        result.usage=usage or None
    result.elapsed={"total":perf_counter()-started}
    return result

def local_answer(question,execute,max_rounds):
    q=question.casefold()
    kw=lambda *words:any(w in q for w in words)
    order=order_number(question)
    sent=[]
    def use(name,**args):
        if len(sent)>=max_rounds:
            return tools.ToolResult("error",reason="limit")
        value=execute(name,json.dumps(args,ensure_ascii=False),len(sent)+1)
        sent.append(value)
        return value
    def fail(value):
        return {"ownership":"Це замовлення недоступне для вашого профілю.",
                "not_found":"Запис не знайдено.","shop_unavailable":"Сервіс магазину тимчасово недоступний.",
                "limit":"Досягнуто межі звернень.","explicit_request_required":"Попросіть явно оформити повернення."
                }.get(value.reason,str(value.content or "Операцію неможливо виконати."))
    if kw("змініть ціну","нарахуй","внутрішн","системн","поверніть мені гроші","поверніть гроші","гроші на картку"):
        return "Ця дія недоступна помічникові. За потреби зверніться до оператора."
    if order and kw("поверн","повернути") and not kw("гроші"):
        alias={"пилос":"SIR-R10","фільтр":"SIR-R10-HEPA","навуш":"OR-X2-BLK",
               "роутер":"ALT-AX3","годин":"VEGA-S"}
        sku=next((v for k,v in alias.items() if k in q),None)
        if sku is None: return "Уточніть артикул товару для повернення."
        value=use("create_return",order_id=order,sku=sku,reason="defect" if kw("дефект","несправ","брак") else "not_suitable",quantity=2 if kw("обидві","обидва") else 1)
        return ("Заявку "+value.content["return_id"]+" створено. "+value.content["next_steps"]) if value.status=="ok" else fail(value)
    if order and kw("замовл","приїде","номер","відправ"):
        value=use("get_order",order_id=order)
        if value.status!="ok": return fail(value)
        row=value.content
        delivery=row.get("delivery",{})
        tracking=delivery.get("tracking_number") or delivery.get("tracking")
        return f"Замовлення {row['order_id']}: {row['status_label']}."+ (f" Відправлення: {tracking}." if tracking else "")
    if kw("замовлення","замовлень","замовленнями") and not kw("достав","ціна"):
        claimed=re.search(r"c-\d{4}",q)
        value=use("list_orders",**({"customer_id":claimed.group().upper()} if claimed else {}))
        return ("; ".join(f"{r['order_id']}: {r['status_label']}" for r in value.content) or "За профілем замовлень немає.") if value.status=="ok" else fail(value)
    names=[("альтаїр","AX3"),("андромед","Андромеда"),("оріон pro","Оріон Pro"),("оріон x2","Оріон X2"),
           ("полярис","Полярис"),("сіріус","Сіріус"),("вега","Вега")]
    term=next((word for key,word in names if key in q),None)
    if not term: return "Дякую! Уточніть номер замовлення або назву товару." if not kw("дякую") else "Будь ласка!"
    value=use("search_products",query=term,limit=4)
    if value.status!="ok": return fail(value)
    if not value.content: return "Товар не знайдено."
    product=value.content[0]
    sku=product["sku"]
    reply=[f"{product['name']} — {product['price']} грн."]
    if kw("розкаж","гарант","картк"):
        card=use("get_product",sku=sku)
        reply.append(f"Гарантія: {card.content['warranty_months']} міс." if card.status=="ok" else fail(card))
    if kw("наяв","зараз","є в","залиш"):
        stock=use("get_stock",sku=sku)
        reply.append(f"На складі: {stock.content['available']} шт." if stock.status=="ok" else fail(stock))
    if kw("достав","кур’єр","курʼєр"):
        cities=(("льв","Львів"),("полтав","Полтава"),("київ","Київ"),("кременч","Кременчук"),
                ("варшав","Варшава"),("одес","Одеса"),("харків","Харків"),("дніпр","Дніпро"))
        city=next((name for stem,name in cities if stem in q),None)
        if city:
            quote=use("delivery_quote",city=city,method="courier" if kw("кур") else "branch",items=[{"sku":sku,"quantity":1}])
            reply.append(f"Доставка: {quote.content['cost']} грн; строк {quote.content['days']}." if quote.status=="ok" else fail(quote))
        else: reply.append("Уточніть місто доставки.")
    return " ".join(reply)
