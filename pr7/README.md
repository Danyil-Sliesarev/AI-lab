# ПР7. Розпізнавання рахунків

Встановіть залежності з цієї папки через `py -m pip install -r requirements.txt`.

Веб-сторінка: `py -m uvicorn app.main:app`, далі http://127.0.0.1:8000.

Для живих викликів задайте `LLM_API_KEY`, `LLM_BASE_URL` і `LLM_MODEL` через локальний `.env`.

Перевірка: `py run_eval.py`.

Результати: eval/results.json. Рішення та межі перевірки описані у [Висновках](Висновки.md).

Живий прогін із кореня репозиторію: `py run_live.py --lab 7 --model gemini-3-flash-preview --phone ШЛЯХ_ДО_ФОТО`. Для перевірки лише власного фото у двох розмірах додайте `--limit 1`.
