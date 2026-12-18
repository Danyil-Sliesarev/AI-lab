"""Перевірка середовища й реального доступу до обох API."""
import sys

from app.weather import WeatherError, get_weather

if __name__ == "__main__":
    print(f"Python {sys.version.split()[0]}")
    try:
        result = get_weather("Kyiv")
    except WeatherError as exc:
        print(f"Помилка ({exc.status}): {exc}")
        sys.exit(1)
    print(result)
