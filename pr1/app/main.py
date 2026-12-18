"""Веб-сторінка й JSON API погоди."""
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse

from . import weather

app = FastAPI(title="Погода за містом — ПР1")
INDEX_PAGE = Path(__file__).parent / "templates" / "index.html"


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return INDEX_PAGE.read_text(encoding="utf-8")


@app.get("/api/weather")
def api_weather(city: str = ""):
    try:
        return weather.get_weather(city)
    except weather.WeatherError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from None
