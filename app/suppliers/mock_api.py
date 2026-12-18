"""Mock supplier APIs (FastAPI) that fail on purpose.

Run:  uvicorn app.suppliers.mock_api:app --port 8000
Docs: http://localhost:8000/docs

Chaos is controlled by MOCK_ERROR_RATE / MOCK_SLOW_RATE / MOCK_SLOW_SECONDS.
Set MOCK_ERROR_RATE=0.3 and call /hotels repeatedly to see 503s, then watch
the reliability layer (app/reliability.py) absorb them.
"""
from __future__ import annotations

import random
import time
from datetime import date

from fastapi import FastAPI, HTTPException, Query

from app.config import settings
from app.suppliers import catalog

app = FastAPI(title="Mock Suppliers (practice project)", version="0.1.0")
_rng = random.Random(20261218)


def chaos() -> None:
    """Inject transient errors and slowness according to settings."""
    roll = _rng.random()
    if roll < settings.mock_error_rate:
        raise HTTPException(status_code=503, detail="mock supplier temporarily unavailable")
    if roll < settings.mock_error_rate + settings.mock_slow_rate:
        time.sleep(settings.mock_slow_seconds)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "mock": True}


@app.get("/destination")
def destination(name: str = "Lisbon") -> dict:
    chaos()
    return catalog.destination_info(name)


@app.get("/flights")
def flights(origin: str = "JFK", destination: str = "Lisbon",
            start: date = Query(...), end: date = Query(...), travellers: int = 2) -> list[dict]:
    chaos()
    return catalog.search_flights(origin, destination, start, end, travellers)


@app.get("/hotels")
def hotels(destination: str = "Lisbon", start: date = Query(...), end: date = Query(...),
           max_nightly_usd: float | None = None) -> list[dict]:
    chaos()
    return catalog.search_hotels(destination, start, end, max_nightly_usd)


@app.get("/activities")
def activities(destination: str = "Lisbon", interests: str = "") -> list[dict]:
    chaos()
    wanted = [i.strip() for i in interests.split(",") if i.strip()]
    return catalog.search_activities(destination, wanted)
