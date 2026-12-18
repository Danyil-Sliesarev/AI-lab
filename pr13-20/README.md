# Маршрутизація звернень ІТ-підтримки

Індивідуальний проєкт ПР13–ПР20. Оператор вводить текст синтетичного звернення і отримує запропоновану категорію та картку довідника. Невизначені або змішані заявки залишаються на ручний перегляд.

## Запуск у Windows

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m scripts.init_db
.\.venv\Scripts\python.exe run.py
```

Відкрийте http://127.0.0.1:8000 і введіть код `demo-local`. Для демонстрації введіть «Проєктор не бачить HDMI». Для режиму E5 встановіть `requirements-e5.txt` у це саме середовище. Один раз завантажте ваги за наявності мережі командою нижче, після чого встановіть `PROVIDER=e5` у `.env` і перезапустіть сервер. Режими `mock` і `recorded` працюють без завантаження ваг або API-ключа.

```powershell
.\.venv\Scripts\python.exe -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('intfloat/multilingual-e5-small', revision='614241f622f53c4eeff9890bdc4f31cfecc418b3')"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m scripts.smoke
```

`/api/health` показує готовність. `/docs` містить OpenAPI. Середовище й опис змінних — у [.env.example](.env.example). Для перевірки з реальними вагами запустіть `py -m eval.probe --cases eval/cases.json --out state/eval.json` після ініціалізації. Основні звіти збережено в `eval/`.

| Етап | Матеріали |
|---|---|
| ПР13 | [Паспорт](docs/passport.md), [backlog](docs/backlog.md), [початкові приклади](eval/initial.json) |
| ПР14 | [Схеми](docs/architecture.md), [контракт](docs/api.md), [ADR](docs/adr/) |
| ПР15 | [Вимірювання E5](docs/model.md), [початковий прогін](eval/initial.e5.json) |
| ПР18 | [Надійність](docs/reliability.md), [порівняння кешу](eval/cache-demo.json) |
| ПР19 | [Оцінювання](docs/evaluation.md), [тести](tests/test_project.py) |
| ПР20 | [Розгортання і відкат](docs/deployment.md), [димова перевірка](scripts/smoke.py) |

Проєкт зберігається в окремому репозиторії. Погодження теми й середовища та повторення перевірки одногрупником виконуються під час здавання.
