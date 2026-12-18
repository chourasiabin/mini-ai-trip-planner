"""Tool layer used by the agents and exposed through the MCP server.

Each tool: validate arguments -> call the (mock) supplier through the
reliability layer -> validate every returned record with Pydantic -> return
typed models or raise a typed error. Suppliers run in-process by default so
the demo works offline with one command; set SUPPLIER_BASE_URL to call the
FastAPI mock supplier service over HTTP instead.
"""
from __future__ import annotations

import random
import time
from datetime import date

from app.config import settings
from app.reliability import (
    CircuitBreaker,
    RetryPolicy,
    TransientToolError,
    ValidationToolError,
    call_with_reliability,
)
from app.schemas import ActivityOption, DestinationInfo, FlightOption, HotelOption
from app.suppliers import catalog

_breaker = CircuitBreaker()
_chaos_rng = random.Random(42)


def _policy() -> RetryPolicy:
    return RetryPolicy(enabled=settings.reliability_on)


def _chaos_in_process() -> None:
    """Same chaos the HTTP mock applies, for in-process calls."""
    roll = _chaos_rng.random()
    if roll < settings.mock_error_rate:
        raise TransientToolError("mock supplier 503 (simulated)")
    if roll < settings.mock_error_rate + settings.mock_slow_rate:
        time.sleep(settings.mock_slow_seconds)


def _call_supplier(path: str, params: dict, local_fn):
    def attempt():
        if settings.supplier_base_url:
            import httpx

            try:
                response = httpx.get(
                    f"{settings.supplier_base_url.rstrip('/')}{path}", params=params, timeout=2.0
                )
            except httpx.HTTPError as exc:
                raise TransientToolError(f"supplier unreachable: {exc}") from exc
            if response.status_code >= 500:
                raise TransientToolError(f"supplier {response.status_code}")
            if response.status_code >= 400:
                raise ValidationToolError(f"supplier rejected request: {response.status_code}")
            return response.json()
        _chaos_in_process()
        return local_fn()

    return call_with_reliability(attempt, _policy(), read_only=True, breaker=_breaker)


def get_destination(destination: str) -> DestinationInfo:
    if not destination.strip():
        raise ValidationToolError("destination is required")
    data = _call_supplier("/destination", {"name": destination},
                          lambda: catalog.destination_info(destination))
    return DestinationInfo.model_validate(data)


def search_flights(origin: str, destination: str, start: date, end: date,
                   travellers: int) -> list[FlightOption]:
    if end <= start:
        raise ValidationToolError("return date must be after departure date")
    if travellers < 1:
        raise ValidationToolError("travellers must be at least 1")
    data = _call_supplier(
        "/flights",
        {"origin": origin, "destination": destination, "start": start.isoformat(),
         "end": end.isoformat(), "travellers": travellers},
        lambda: catalog.search_flights(origin, destination, start, end, travellers),
    )
    return [FlightOption.model_validate(row) for row in data]


def search_hotels(destination: str, start: date, end: date,
                  max_nightly_usd: float | None = None) -> list[HotelOption]:
    if end <= start:
        raise ValidationToolError("check-out must be after check-in")
    params: dict = {"destination": destination, "start": start.isoformat(),
                    "end": end.isoformat()}
    if max_nightly_usd is not None:
        params["max_nightly_usd"] = max_nightly_usd
    data = _call_supplier(
        "/hotels", params,
        lambda: catalog.search_hotels(destination, start, end, max_nightly_usd),
    )
    return [HotelOption.model_validate(row) for row in data]


def search_activities(destination: str, interests: list[str] | None = None) -> list[ActivityOption]:
    interests = interests or []
    data = _call_supplier(
        "/activities", {"destination": destination, "interests": ",".join(interests)},
        lambda: catalog.search_activities(destination, interests),
    )
    return [ActivityOption.model_validate(row) for row in data]
