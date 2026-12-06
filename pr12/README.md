# ПР12. Оцінювання AI-функції

Встановіть залежності з цієї папки через `py -m pip install -r requirements.txt`.

Для живих викликів задайте `LLM_API_KEY`, `LLM_BASE_URL` і `LLM_MODEL` через локальний `.env`. Для судді додайте `JUDGE_MODEL` та `JUDGE_API_KEY`, після чого запустіть `py eval/run.py --target drafts --cases eval/cases/drafts.json --k 3`.

Перевірка: `py run_local.py`.

Результати: eval/results/. Рішення та межі перевірки описані у [Висновках](Висновки.md).
