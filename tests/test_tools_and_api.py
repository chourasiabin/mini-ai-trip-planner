from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import tools
from app.reliability import ValidationToolError
from app.schemas import HotelOption
from app.suppliers.mock_api import app

START, END = date(2027, 5, 10), date(2027, 5, 14)


def test_search_hotels_validated():
    hotels = tools.search_hotels("Lisbon", START, END)
    assert hotels and all(isinstance(h, HotelOption) for h in hotels)
    assert hotels[0].nightly_usd <= hotels[-1].nightly_usd


def test_search_flights_total_for_travellers():
    flights = tools.search_flights("JFK", "Lisbon", START, END, travellers=2)
    assert flights and all(f.price_usd > 0 for f in flights)


def test_invalid_dates_rejected_without_retry():
    with pytest.raises(ValidationToolError):
        tools.search_hotels("Lisbon", END, START)


def test_mock_api_health_and_hotels(monkeypatch):
    monkeypatch.setattr("app.suppliers.mock_api.settings",
                        type("S", (), {"mock_error_rate": 0.0, "mock_slow_rate": 0.0,
                                       "mock_slow_seconds": 0.0})())
    client = TestClient(app)
    assert client.get("/health").json()["status"] == "ok"
    response = client.get("/hotels", params={"start": "2027-05-10", "end": "2027-05-14"})
    assert response.status_code == 200
    assert response.json()[0]["name"]


def test_hotel_total_includes_resort_fee():
    hotel = HotelOption(id="x", name="X", neighbourhood="Baixa", nightly_usd=100,
                        resort_fee_usd_per_night=15, rating=4.5)
    assert hotel.total_usd(4) == 460.0
