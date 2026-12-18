"""Інтеграція з Open-Meteo, незалежна від FastAPI."""
import math

import requests

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT = (3, 8)


class WeatherError(Exception):
    """Помилка з повідомленням для користувача та HTTP-статусом."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _get_json(url: str, params: dict) -> dict:
    try:
        response = requests.get(url, params=params, timeout=TIMEOUT)
    except requests.Timeout as exc:
        raise WeatherError(504, "Погодний сервіс відповідає надто довго. Спробуйте ще раз.") from exc
    except requests.RequestException as exc:
        raise WeatherError(503, "Погодний сервіс недоступний. Спробуйте пізніше.") from exc

    if response.status_code == 429 or response.status_code >= 500:
        raise WeatherError(503, "Погодний сервіс тимчасово недоступний або перевищено ліміт запитів.")
    if not 200 <= response.status_code < 300:
        raise WeatherError(502, "Погодний сервіс відхилив запит.")

    try:
        data = response.json()
    except ValueError as exc:
        raise WeatherError(502, "Погодний сервіс повернув некоректний JSON.") from exc

    if not isinstance(data, dict):
        raise WeatherError(502, "Неочікуваний формат відповіді погодного сервісу.")
    return data


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WeatherError(502, "У відповіді погодного сервісу бракує коректних числових даних.")
    try:
        number = float(value)
    except OverflowError as exc:
        raise WeatherError(502, "У відповіді погодного сервісу некоректне число.") from exc
    if not math.isfinite(number):
        raise WeatherError(502, "У відповіді погодного сервісу некоректне число.")
    return number


def get_weather(city: str) -> dict:
    city = city.strip()
    if not 2 <= len(city) <= 100:
        raise WeatherError(400, "Введіть назву міста довжиною від 2 до 100 символів.")

    locations = _get_json(
        GEOCODING_URL,
        {"name": city, "count": 1, "language": "uk", "format": "json"},
    )
    results = locations.get("results", [])
    if not isinstance(results, list):
        raise WeatherError(502, "Неочікуваний формат відповіді геокодування.")
    if not results:
        raise WeatherError(404, "Місто не знайдено. Перевірте назву.")

    location = results[0]
    if not isinstance(location, dict) or not isinstance(location.get("name"), str):
        raise WeatherError(502, "У відповіді геокодування бракує назви міста.")
    latitude = _number(location.get("latitude"))
    longitude = _number(location.get("longitude"))
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise WeatherError(502, "Погодний сервіс повернув некоректні координати.")

    forecast = _get_json(
        FORECAST_URL,
        {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,wind_speed_10m",
            "temperature_unit": "celsius",
            "wind_speed_unit": "kmh",
            "timezone": "auto",
        },
    )
    current = forecast.get("current")
    if not isinstance(current, dict) or not isinstance(current.get("time"), str):
        raise WeatherError(502, "У відповіді погодного сервісу бракує поточної погоди.")

    temperature = _number(current.get("temperature_2m"))
    wind = _number(current.get("wind_speed_10m"))
    return {
        "city": location["name"],
        "country": location.get("country", ""),
        "temperature": temperature,
        "wind_speed": wind,
        "temperature_unit": "°C",
        "wind_speed_unit": "км/год",
        "time": current["time"],
    }
