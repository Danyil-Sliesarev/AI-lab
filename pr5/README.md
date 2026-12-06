# ПР5. Семантичний пошук

Встановіть залежності з цієї папки через `py -m pip install -r requirements.txt`.

Веб-сторінка: `py -m uvicorn app.main:app`, далі http://127.0.0.1:8000.

Для E5 встановіть `py -m pip install sentence-transformers`, задайте `EMBEDDING_MODEL=intfloat/multilingual-e5-small` і перебудуйте індекс. Для виміру ПР6 з E5 поріг становив 0,79.

Перевірка: `py ingest.py; py run_eval.py`.

Результати: compare/results.json і compare/results.e5.json. Рішення та межі перевірки описані у [Висновках](Висновки.md).
