"""Перевірка HTTP-ендпоінта ПР1: локальні збої й реальні запити."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import requests
from fastapi.testclient import TestClient

from app import weather
from app.main import app

client = TestClient(app)


def response(data=None, status=200, raw=None):
    item = requests.Response()
    item.status_code = status
    item.encoding = "utf-8"
    item._content = raw if raw is not None else json.dumps(data).encode("utf-8")
    return item


def verify_errors():
    location = response({"results": [{"name": "Київ", "latitude": 50.45, "longitude": 30.52}]})
    forecast = response({"current": {"temperature_2m": 10.1, "wind_speed_10m": 7.3, "time": "2026-01-01T10:00"}})

    with patch.object(weather.requests, "get", side_effect=[location, forecast]) as get:
        result = client.get("/api/weather", params={"city": "Київ"})
        assert result.status_code == 200 and result.json()["temperature"] == 10.1
        assert get.call_args_list[0].kwargs["params"]["name"] == "Київ"
        assert get.call_args_list[1].kwargs["params"]["current"] == "temperature_2m,wind_speed_10m"
        assert all(call.kwargs["timeout"] == weather.TIMEOUT for call in get.call_args_list)

    cases = [
        ("missing results", [response({})], 404),
        ("empty results", [response({"results": []})], 404),
        ("invalid results", [response({"results": None})], 502),
        ("upstream 400", [response({}, 400)], 502),
        ("upstream 429", [response({}, 429)], 503),
        ("upstream 503", [response({}, 503)], 503),
        ("connect error", [requests.ConnectionError("offline")], 503),
        ("timeout", [requests.Timeout("slow")], 504),
        ("invalid JSON", [response(raw=b"not json")], 502),
        ("invalid JSON structure", [response([])], 502),
        ("missing coordinates", [response({"results": [{"name": "Київ"}]})], 502),
        ("missing weather", [location, response({})], 502),
        ("incorrect temperature", [location, response({"current": {"time": "2026-01-01T10:00", "temperature_2m": None, "wind_speed_10m": 3}})], 502),
        ("forecast timeout", [location, requests.Timeout("slow")], 504),
    ]
    for name, calls, expected in cases:
        with patch.object(weather.requests, "get", side_effect=calls):
            result = client.get("/api/weather", params={"city": "Kyiv"})
            assert result.status_code == expected, (name, result.status_code, result.text)
            assert result.json()["detail"]
            print(f"{name}: {expected}")

    with patch.object(weather.requests, "get") as get:
        for city in ("", "   ", "a", "x" * 101):
            assert client.get("/api/weather", params={"city": city}).status_code == 400
        assert client.get("/api/weather").status_code == 400
        get.assert_not_called()
    assert client.get("/").status_code == 200
    print("Local HTTP checks passed")


def verify_live(record: bool):
    sample_dir = Path(__file__).parent / "samples"
    actual_get = requests.get
    checks = []

    for city, expected in (("Kyiv", 200), ("Košice", 200), ("Budapest", 200), ("zzzz-no-such-city-12345", 404), ("", 400)):
        observed = []

        def capture(url, **kwargs):
            result = actual_get(url, **kwargs)
            observed.append({"url": url, "params": kwargs["params"], "status": result.status_code, "body": result.json()})
            return result

        with patch.object(weather.requests, "get", side_effect=capture):
            reply = client.get("/api/weather", params={"city": city})

        entry = {"city": city, "expected": expected, "actual": reply.status_code, "response": reply.json()}
        checks.append(entry)
        print(json.dumps(entry, ensure_ascii=False))
        if record and observed:
            sample_dir.mkdir(exist_ok=True)
            file = sample_dir / f"case-{len(checks)}.json"
            file.write_text(json.dumps(observed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        assert reply.status_code == expected, entry

    if record:
        sample_dir.mkdir(exist_ok=True)
        (sample_dir / "live-results.json").write_text(
            json.dumps({"checked_at_utc": datetime.now(timezone.utc).isoformat(), "checks": checks}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Перевірити реальний Open-Meteo")
    parser.add_argument("--record", action="store_true", help="Зберегти фактичні відповіді (з --live)")
    args = parser.parse_args()
    verify_errors()
    if args.live:
        verify_live(args.record)
