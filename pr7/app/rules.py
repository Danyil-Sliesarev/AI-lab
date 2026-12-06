"""Програмні правила: перевірка змісту вилучених даних.

Схема (`app/schema.py`) каже, що IBAN — рядок, а сума — число. Чи це
справжній IBAN і чи сходиться сума з позиціями, схема не знає. Це знає
документ: у рахунку багато надлишковості — контрольні розряди в кодах,
підсумки, що мають дорівнювати сумі рядків, ПДВ, що має дорівнювати
п'ятій частині. Модель, яка прочитала 8 замість 3, цю надлишковість
порушує, і код це бачить. Правила тут не знають ні про модель, ні про
веб-рівень: на вході — перевірений за схемою словник, на виході — перелік
знайдених проблем.

Набір правил задано (розділ 2 практичної роботи):

* IBAN: формат і контрольне число за ISO 13616 (залишок mod 97);
* код постачальника й покупця: 8 цифр ЄДРПОУ з контрольним розрядом
  або 10 цифр РНОКПП;
* арифметика: кількість × ціна = сума в кожному рядку; сума рядків =
  разом без ПДВ; ПДВ = 20 % (або нуль для неплатника); разом + ПДВ =
  до сплати — з допуском на округлення, який ви оберете й обґрунтуєте;
* дати: існують, не з майбутнього, строк дії не раніше дати рахунку;
* покупець — ваша компанія (`reference/company.json`);
* постачальник відомий, і IBAN збігається з довідником
  (`reference/suppliers.json`);
* обовʼязкові поля присутні.

Рішення — ваші: які правила дають помилку, а які — попередження; чи
перевіряти правило, якщо потрібного поля немає; як рахувати гроші, щоб
0,1 + 0,2 не дало 0,30000000000000004.
"""

import json
from dataclasses import dataclass
from pathlib import Path

REFERENCE_DIR = Path(__file__).resolve().parent.parent / "reference"


@dataclass
class Issue:
    """Проблема, знайдена правилом.

    `field` — шлях до поля, наприклад `supplier.iban` чи `items.1.amount`
    (другий рядок: індекс — з нуля); сторінка підсвічує поле з таким
    шляхом. `rule` — коротка назва
    правила. `message` — пояснення для людини, яка перевірятиме документ.
    `severity` — `error` або `warning`; що з цього випливає для рішення,
    вирішує `app/extraction.py`.
    """

    field: str
    rule: str
    message: str
    severity: str = "error"


def load_reference() -> tuple[dict, list[dict]]:
    """Прочитати реквізити своєї компанії й довідник постачальників."""
    company = json.loads((REFERENCE_DIR / "company.json").read_text(encoding="utf-8"))
    suppliers = json.loads((REFERENCE_DIR / "suppliers.json").read_text(encoding="utf-8"))
    return company, suppliers


def check(document: dict) -> list[Issue]:
    """Застосувати правила до вилученого документа.

    Порожній перелік означає, що правила нічого не знайшли, — а не що
    документ прочитано правильно. Різниця між цими двома речами і є
    предметом перевірки на наборі зразків.
    """
    import re
    from datetime import date
    from decimal import Decimal
    company,suppliers=load_reference()
    problems=[]
    def issue(field,rule,text,severity="error"):
        problems.append(Issue(field,rule,text,severity))
    def code_ok(raw):
        if not raw or not re.fullmatch(r"[0-9]{8}|[0-9]{10}",raw): return False
        ds=list(map(int,raw))
        if len(ds)==10: return sum(a*b for a,b in zip(ds,(-1,5,7,9,4,6,10,5,7)))%11%10==ds[-1]
        weights=(7,1,2,3,4,5,6) if 30_000_000<=int(raw)<=60_000_000 else (1,2,3,4,5,6,7)
        c=sum(a*b for a,b in zip(ds,weights))%11
        if c==10: c=sum(a*(b+2) for a,b in zip(ds,weights))%11
        return c%10==ds[-1]
    if document["document_type"]!="рахунок":
        issue("document_type","type","Документ не є рахунком.")
        return problems
    supplier=document.get("supplier") or {}
    buyer=document.get("buyer") or {}
    for key in ("number","date","supplier","buyer","items","total_without_vat","vat","total"):
        if document.get(key) in (None,"",[]):
            issue(key,"required","Поле відсутнє або не читається.")
    for name,value in (("supplier",supplier),("buyer",buyer)):
        code=normalize_id(value.get("code"))
        if not value.get("name"):
            issue(name+".name","required","Назву не вказано.")
        if not code_ok(code):
            issue(name+".code","checksum","Код не пройшов перевірку.")
    if normalize_id(buyer.get("code"))!=company["code"]:
        issue("buyer.code","buyer","Покупець не збігається з нашою компанією.")
    iban=normalize_id(supplier.get("iban"))
    valid_iban=bool(re.fullmatch(r"UA[0-9]{27}",iban))
    if valid_iban:
        rotated=iban[4:]+iban[:4]
        valid_iban=int("".join(ch if ch.isdigit() else str(ord(ch)-55) for ch in rotated))%97==1
    if not valid_iban: issue("supplier.iban","iban","IBAN має неправильний формат або контрольне число.")
    reference=next((x for x in suppliers if x["code"]==normalize_id(supplier.get("code"))),None)
    if reference is None: issue("supplier.code","reference","Постачальника немає у довіднику.","warning")
    elif iban!=normalize_id(reference["iban"]): issue("supplier.iban","reference","IBAN не збігається з довідником.")
    try:
        issued=date.fromisoformat(document.get("date") or "")
        if issued>date.today(): issue("date","future","Дата рахунку у майбутньому.")
        until=document.get("valid_until")
        if until:
            due=date.fromisoformat(until)
            if due<issued: issue("valid_until","dates","Строк дії передує даті рахунку.")
    except ValueError: issue("date","format","Дата має бути календарною і в форматі YYYY-MM-DD.")
    close=lambda a,b:abs(a-b)<=Decimal("0.02")
    amounts=[]
    for i,line in enumerate(document.get("items") or []):
        base=f"items.{i}"
        if not line.get("name") or not line.get("unit"):
            issue(base,"required","Назва або одиниця позиції відсутня.")
        if any(line.get(k) is None for k in ("quantity","price","amount")):
            issue(base,"required","Не всі числові поля позиції прочитано.")
            continue
        qty,price,amount=(Decimal(str(line[k])) for k in ("quantity","price","amount"))
        if qty<=0 or price<0 or amount<0 or not close(qty*price,amount):
            issue(base,"line_sum","Кількість × ціна не збігається із сумою.")
        amounts.append(amount)
    if all(document.get(k) is not None for k in ("total_without_vat","vat","total")):
        subtotal,tax,total=(Decimal(str(document[k])) for k in ("total_without_vat","vat","total"))
        if amounts and not close(sum(amounts),subtotal): issue("total_without_vat","sum","Сума рядків відрізняється.")
        if not close(subtotal+tax,total): issue("total","sum","Підсумок не дорівнює «разом + ПДВ».")
        if reference and not close(tax,subtotal*Decimal("0.20") if reference["vat_payer"] else Decimal(0)):
            issue("vat","tax","ПДВ не відповідає довіднику.")
    for label in document.get("uncertain",[]): issue(label,"uncertain","Модель позначила поле як нечитабельне.","warning")
    return problems

def normalize_id(value):
    return ''.join((value or '').upper().split())

