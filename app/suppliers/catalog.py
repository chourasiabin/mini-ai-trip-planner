"""Fictional mock supplier catalogue (practice data only).

Pure functions returning plain dicts, shared by the FastAPI mock supplier
service, the MCP server, and the in-process tool layer. Prices are invented
for learning; they are not real fares or rates.
"""
from __future__ import annotations

from datetime import date, timedelta

HOTELS = [
    {"id": "casa-alfama", "name": "Casa Alfama", "neighbourhood": "Alfama",
     "nightly_usd": 132.0, "resort_fee_usd_per_night": 0.0, "rating": 4.7,
     "tags": ["walking", "food", "historic", "breakfast"]},
    {"id": "tagus-view", "name": "Tagus View", "neighbourhood": "Baixa",
     "nightly_usd": 168.0, "resort_fee_usd_per_night": 16.0, "rating": 4.5,
     "tags": ["pool", "gym", "central", "business"]},
    {"id": "baixa-central", "name": "Baixa Central", "neighbourhood": "Baixa",
     "nightly_usd": 96.0, "resort_fee_usd_per_night": 0.0, "rating": 4.3,
     "tags": ["budget", "walking", "accessible", "central"]},
    {"id": "belem-riverside", "name": "Belem Riverside", "neighbourhood": "Belem",
     "nightly_usd": 121.0, "resort_fee_usd_per_night": 9.0, "rating": 4.6,
     "tags": ["quiet", "museums", "walking", "breakfast", "family"]},
]

ACTIVITIES = [
    {"id": "food-walk", "name": "Baixa & Alfama Food Walk", "category": "food",
     "price_usd_per_person": 68.0, "duration_hours": 3.0,
     "description": "Custard tarts, bifana, cheese, and vinho verde with a local guide."},
    {"id": "old-town-walk", "name": "Alfama Old Town Walking Tour", "category": "walking",
     "price_usd_per_person": 34.0, "duration_hours": 2.5,
     "description": "Cathedral, steep lanes, and miradouro viewpoints."},
    {"id": "belem-walk", "name": "Belem Monastery & Custard Tart Walk", "category": "walking",
     "price_usd_per_person": 39.0, "duration_hours": 3.0,
     "description": "Jeronimos Monastery, Belem Tower, and the famous bakery."},
    {"id": "cooking-class", "name": "Pasteis de Nata Cooking Class", "category": "food",
     "price_usd_per_person": 79.0, "duration_hours": 3.5,
     "description": "Bake custard tarts and a bacalhau dish."},
    {"id": "sintra-day-trip", "name": "Sintra Palaces Day Trip", "category": "day-trip",
     "price_usd_per_person": 92.0, "duration_hours": 8.0,
     "description": "Train to Sintra for palaces and gardens."},
    {"id": "fado-dinner", "name": "Fado Dinner in Alfama", "category": "food",
     "price_usd_per_person": 58.0, "duration_hours": 2.5,
     "description": "Traditional dinner with live fado music."},
]


def destination_info(destination: str) -> dict:
    return {
        "name": destination,
        "summary": (
            f"{destination} (practice data): historic neighbourhoods, great food, "
            "viewpoints, and easy day trips."
        ),
        "neighbourhoods": ["Alfama", "Baixa", "Belem", "Bairro Alto"],
        "tips": [
            "Comfortable shoes: the old town is hilly.",
            "Book popular fado restaurants and monastery tickets ahead.",
            "A 24-hour transport pass covers metro, bus, and tram.",
        ],
    }


def search_flights(origin: str, destination: str, start: date, end: date,
                   travellers: int) -> list[dict]:
    base = [
        ("mockair-101", "Mock Air", 412.0, 0, 7.1),
        ("mockair-204", "Mock Air", 356.0, 1, 9.4),
        ("skytest-77", "SkyTest", 489.0, 0, 6.8),
    ]
    return [
        {"id": fid, "airline": airline, "origin": origin, "destination": "LIS",
         "depart_date": start.isoformat(), "return_date": end.isoformat(),
         "price_usd": round(per_person * travellers, 2), "stops": stops,
         "duration_hours": duration}
        for fid, airline, per_person, stops, duration in base
    ]


def search_hotels(destination: str, start: date, end: date,
                  max_nightly_usd: float | None = None) -> list[dict]:
    hotels = [dict(h) for h in HOTELS]
    if max_nightly_usd is not None:
        hotels = [h for h in hotels if h["nightly_usd"] <= max_nightly_usd]
    return sorted(hotels, key=lambda h: h["nightly_usd"])


def search_activities(destination: str, interests: list[str] | None = None) -> list[dict]:
    activities = [dict(a) for a in ACTIVITIES]
    if interests:
        wanted = {i.lower() for i in interests}
        activities.sort(key=lambda a: 0 if a["category"] in wanted else 1)
    return activities


def default_dates() -> tuple[date, date]:
    start = date.today() + timedelta(days=60)
    return start, start + timedelta(days=4)
