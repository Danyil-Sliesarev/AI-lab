"""Конвеєр відповіді за базою знань: від питання до відповіді з джерелами.

Це єдине місце, яке знає всі кроки послідовно: знайти фрагменти
(`retrieval.retrieve`), зібрати з них контекст (`retrieval.build_context`),
спитати модель (`llm.ask`), перевірити те, що вона повернула, і скласти
результат для веб-рівня. Модулі-учасники одне про одного не знають:
пошук не знає про модель, модель — про індекс, веб-рівень — ні про що з
цього.

Функція `answer` — заготовка. Порядок кроків очевидний; рішення — ні:

* що робити, коли пошук не повернув нічого придатного: не викликати
  модель і відповісти наперед заданим текстом, чи викликати все одно —
  і чому;
* чи довіряти полю «відповідь знайдено», яке заповнила сама модель, і
  чим його перевірити: наприклад, чи існують названі нею номери джерел
  серед показаних, чи не порожній їх перелік;
* що показувати як джерела: лише ті фрагменти, на які модель послалася,
  чи всі, які їй показали;
* що потрапляє в `retrieved` — те, що бачила модель, — і чи віддавати
  це користувачеві чи лише вам для налагодження;
* що рахувати окремо: час пошуку і час генерації — це різні витрати, і
  на сторінці вони показуються окремо.
"""

from dataclasses import dataclass, field

from .index import Hit, SearchIndex
from .keyword import KeywordIndex
from .retrieval import Source


@dataclass
class Answer:
    """Результат конвеєра — те, з чим працює веб-рівень.

    `text` — відповідь для клієнта. `found` — чи відповідь спирається на
    базу знань (після вашої перевірки, а не зі слів моделі). `sources` —
    джерела, які показуються під відповіддю. `retrieved` — фрагменти,
    які бачила модель, для налагодження: за ними видно, чия це помилка —
    пошуку чи генерації. `elapsed` — час за етапами, наприклад
    `{"retrieval": 0.04, "generation": 1.9}`. `usage` — токени запиту й
    відповіді, якщо модель викликалась.
    """

    text: str
    found: bool
    sources: list[Source] = field(default_factory=list)
    retrieved: list[Hit] = field(default_factory=list)
    model: str | None = None
    elapsed: dict = field(default_factory=dict)
    usage: dict | None = None


def answer(
    question: str,
    index: SearchIndex,
    keyword_index: KeywordIndex | None,
    filters: dict | None = None,
) -> Answer:
    """Відповісти на питання за базою знань.

    Заготовка: знайти → відібрати → зібрати контекст → спитати модель →
    перевірити → скласти `Answer`. Що саме відбувається на кожній стрілці,
    описано вгорі модуля й у розділі 2 практичної роботи.

    `filters` — те, що передала сторінка (наприклад, товар). Запобіжники,
    які не залежать від користувача, — не тут і не в аргументах, а в
    `retrieval.retrieve`.
    """
    import re
    from time import perf_counter
    from . import llm, schema
    from .retrieval import retrieve, build_context
    from .provider import validate_question
    question=validate_question(question)
    started=perf_counter()
    hits=retrieve(question,index,keyword_index,filters)
    context,sources=build_context(hits)
    elapsed={"retrieval":perf_counter()-started}
    unknown="У чинній базі знань немає достатньо інформації. Зверніться до оператора."
    if not sources: return Answer(unknown,False,retrieved=hits,elapsed=elapsed)
    raw=llm.ask(question,context)
    elapsed["generation"]=raw["elapsed"]
    try:
        parsed=schema.validate(raw["text"])
        cited=set(parsed["citations"])
        shown={source.ref for source in sources}
        in_text={int(ref) for ref in re.findall(r"\[(\d+)\]",parsed["reply"])}
        valid=parsed["found"] and bool(cited) and cited==in_text and cited<=shown
    except ValueError:
        valid=False
    return Answer(parsed["reply"] if valid else unknown,valid,
                  [s for s in sources if s.ref in cited] if valid else [],hits,raw["model"],elapsed,raw["usage"])

