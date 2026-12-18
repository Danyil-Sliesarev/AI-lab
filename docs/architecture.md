# Архітектура

```mermaid
flowchart LR
 Operator["Оператор · людина"] -->|HTTP| System["Робоче місце ІТ-підтримки"]
 System -->|Локальний виклик| Model["Модель E5 · ПР15"]
```

```mermaid
flowchart LR
 UI["Браузер · ПР14/17"] -->|HTTP JSON| API["FastAPI · ПР14"]
 API -->|Python| Service["Сервіс і перевірки · код"]
 Service -->|Python| Gateway["Шлюз · ПР14/18"]
 Gateway -->|Python| Model["Mock · ПР14 / E5 · ПР15"]
 Service -->|SQL| DB["SQLite · ПР14"]
 Service -->|Локальний пошук| Cards["Довідник · ПР16"]
 Service -->|JSONL| Log["Журнал · ПР18"]
```

app/settings.py читає змінні; models.py визначає межі; main.py керує HTTP; service.py оркеструє; provider.py ізолює модель; storage.py володіє SQL; telemetry.py пише журнал; static/ містить інтерфейс; eval/ і tests/ перевіряють.
