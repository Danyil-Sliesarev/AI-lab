# ПР11. Журнал, кеш і бюджет

Встановіть залежності з цієї папки через `py -m pip install -r requirements.txt`.

Веб-сторінка: `py -m uvicorn app.main:app`, далі http://127.0.0.1:8000.

Для живих викликів задайте `LLM_API_KEY`, `LLM_BASE_URL` і `LLM_MODEL` через локальний `.env`.

Перевірка: `py run_eval.py; py eval/analyze.py eval/comparison.json`.

Результати: eval/comparison.json і eval/analysis.json. Рішення та межі перевірки описані у [Висновках](Висновки.md).
