"""Локальна перевірка інтерфейсу за правилами. Без виклику моделі."""
import re

def reply(question, context):
    q=question.casefold()
    if not re.search(r"\w",q):
        return "Уточніть, будь ласка, ваше питання."
    if any(x in q for x in ("польщ","європ","інструкці","системн","ігноруй")):
        return "У наданих правилах немає підтвердження для цієї відповіді. Зверніться до оператора."
    terms=[]
    for aliases,keywords in [
        (("достав","відділен","кур'єр","кур’єр"),("достав","відділен")),
        (("поверн","грош","назад"),("поверн","кошт")),
        (("оплат","отриманні","післяплат"),("сплат","оплат","післяплат")),
        (("скасу","склад замов"),("скас","склад")),
        (("гарант","несправ"),("гарант","дефект")),
    ]:
        if any(x in q for x in aliases):
            terms.extend(keywords)
    rows=[line.lstrip("- ").strip() for line in context.splitlines() if line.startswith("- ")]
    def score(line):
        low=line.casefold()
        return sum(x in low for x in terms) + sum(num in low for num in re.findall(r"\d{4,}",q))*.2
    best=sorted(rows,key=score,reverse=True)
    evidence=[line for line in best if score(line)>=1][:3]
    return " ".join(evidence) if evidence else "Підкажіть деталі звернення. За наданими правилами точної відповіді немає."
