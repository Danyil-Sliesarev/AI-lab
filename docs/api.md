# Контракт

- GET / — інтерфейс, 200.
- GET /api/health — готовність, версія, модель, режим, стан SQLite, карток і запобіжника, 200 або 503.
- POST /api/triage — X-Access-Token і JSON: text (3–800 символів), bypass_cache (bool). Успіх 200: request_id, category, status, card, mode, cached. Помилки 401, 413, 422, 429, 500 і 503; Retry-After для лімітів.
- Помилка: {"error":{"kind":"...","message":"...","retryable":false,"request_id":"..."}}. Відповідь містить X-Request-ID.
- Провайдер приймає ProviderInput з очищеним текстом і версією шаблону, повертає Prediction (category); unknown означає недостатність фактів. Результат проходить Pydantic і предметні правила.
- Синхронна операція з дедлайном. API не змінює черги та не має маршрутів чужих ресурсів.
