"""Fictional mock supplier catalogue (practice data only).

Pure functions returning plain dicts, shared by the FastAPI mock supplier
service, the MCP server, and the in-process tool layer. Prices are invented
for learning; they are not real fares or rates.
"""
from __future__ import annotations

from datetime import date, timedelta
import hashlib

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


AIRPORT_CODES = {
    "lisbon": "LIS", "chicago": "ORD", "paris": "CDG", "rome": "FCO",
    "barcelona": "BCN", "madrid": "MAD", "porto": "OPO", "london": "LHR",
    "tokyo": "HND", "new york": "JFK", "san francisco": "SFO",
    "los angeles": "LAX", "miami": "MIA", "seattle": "SEA",
    "denver": "DEN", "boston": "BOS", "atlanta": "ATL", "dallas": "DFW",
    "houston": "IAH", "amsterdam": "AMS", "berlin": "BER", "dublin": "DUB",
    "toronto": "YYZ", "vancouver": "YVR", "sydney": "SYD",
}


def _seed(destination: str) -> int:
    """Stable per-destination seed so mock prices don't change between runs."""
    return int(hashlib.sha256(destination.strip().lower().encode()).hexdigest()[:8], 16)


def _is_lisbon(destination: str) -> bool:
    return destination.strip().lower() in {"lisbon", "lis"}


def destination_info(destination: str) -> dict:
    if _is_lisbon(destination):
        return {
            "name": "Lisbon",
            "summary": (
                "Lisbon (practice data): historic neighbourhoods, great food, "
                "viewpoints, and easy day trips."
            ),
            "neighbourhoods": ["Alfama", "Baixa", "Belem", "Bairro Alto"],
            "tips": [
                "Comfortable shoes: the old town is hilly.",
                "Book popular fado restaurants and monastery tickets ahead.",
                "A 24-hour transport pass covers metro, bus, and tram.",
            ],
        }
    name = destination.strip().title() if len(destination.strip()) != 3 else destination.strip().upper()
    return {
        "name": name,
        "summary": f"{name} (fictional practice data generated for this destination).",
        "neighbourhoods": ["Central", "Old Town", "Riverside", "University District"],
        "tips": [
            "Mock data only: check real opening hours and transport before travelling.",
            "Book popular attractions ahead in peak season.",
            "A multi-day transit pass usually beats single tickets.",
        ],
    }


def search_flights(origin: str, destination: str, start: date, end: date,
                   travellers: int) -> list[dict]:
    code = AIRPORT_CODES.get(destination.strip().lower(),
                             destination.strip().upper()[:3])
    # Lisbon keeps the original fares so the scripted demo totals are stable;
    # other destinations get a deterministic mock fare adjustment.
    adjust = 0.0 if _is_lisbon(destination) else float(_seed(destination) % 240 - 80)
    base = [
        ("mockair-101", "Mock Air", 412.0 + adjust, 0, 7.1),
        ("mockair-204", "Mock Air", 356.0 + adjust, 1, 9.4),
        ("skytest-77", "SkyTest", 489.0 + adjust, 0, 6.8),
    ]
    return [
        {"id": fid, "airline": airline, "origin": origin, "destination": code,
         "depart_date": start.isoformat(), "return_date": end.isoformat(),
         "price_usd": round(max(per_person, 59.0) * travellers, 2),
         "stops": stops, "duration_hours": duration}
        for fid, airline, per_person, stops, duration in base
    ]


def _generated_hotels(destination: str) -> list[dict]:
    name = destination.strip().title() if len(destination.strip()) != 3 else destination.strip().upper()
    slug = "-".join(name.lower().split())
    base = 82 + _seed(destination) % 55
    specs = [
        ("central", f"{name} Central Hotel", "Central", base, 0.0, 4.3,
         ["budget", "walking", "accessible", "central"]),
        ("old-town", f"{name} Old Town Hotel", "Old Town", base + 36, 0.0, 4.7,
         ["walking", "food", "historic", "breakfast"]),
        ("riverside", f"{name} Riverside Hotel", "Riverside", base + 25, 9.0, 4.6,
         ["quiet", "museums", "walking", "breakfast", "family"]),
        ("grand", f"The Grand {name}", "Central", base + 72, 16.0, 4.5,
         ["pool", "gym", "central", "business"]),
    ]
    return [
        {"id": f"{slug}-{suffix}", "name": hotel, "neighbourhood": area,
         "nightly_usd": float(nightly), "resort_fee_usd_per_night": fee,
         "rating": rating, "tags": tags}
        for suffix, hotel, area, nightly, fee, rating, tags in specs
    ]


def search_hotels(destination: str, start: date, end: date,
                  max_nightly_usd: float | None = None) -> list[dict]:
    hotels = [dict(h) for h in HOTELS] if _is_lisbon(destination) \
        else _generated_hotels(destination)
    if max_nightly_usd is not None:
        hotels = [h for h in hotels if h["nightly_usd"] <= max_nightly_usd]
    return sorted(hotels, key=lambda h: h["nightly_usd"])


def _generated_activities(destination: str) -> list[dict]:
    name = destination.strip().title() if len(destination.strip()) != 3 else destination.strip().upper()
    slug = "-".join(name.lower().split())
    specs = [
        ("food-walk", f"{name} Food Walk", "food", 64.0, 3.0,
         f"Local specialities and market stops with a guide in {name}."),
        ("old-town-walk", f"{name} Old Town Walking Tour", "walking", 32.0, 2.5,
         f"Historic streets, landmarks, and viewpoints in {name}."),
        ("museum", f"{name} Museum Highlights", "museums", 28.0, 2.0,
         f"Skip-the-line entry and highlights tour in {name}."),
        ("cooking-class", f"{name} Cooking Class", "food", 74.0, 3.5,
         f"Cook a local dish with a chef in {name}."),
        ("day-trip", f"{name} Day Trip", "day-trip", 88.0, 8.0,
         f"Guided day trip to a nearby town from {name}."),
        ("evening", f"{name} Evening Tour", "nightlife", 45.0, 2.5,
         f"Evening sights and local nightlife in {name}."),
    ]
    return [
        {"id": f"{slug}-{suffix}", "name": title, "category": category,
         "price_usd_per_person": price, "duration_hours": hours,
         "description": description}
        for suffix, title, category, price, hours, description in specs
    ]


def search_activities(destination: str, interests: list[str] | None = None) -> list[dict]:
    activities = [dict(a) for a in ACTIVITIES] if _is_lisbon(destination) \
        else _generated_activities(destination)
    if interests:
        wanted = {i.lower() for i in interests}
        activities.sort(key=lambda a: 0 if a["category"] in wanted else 1)
    return activities


def default_dates() -> tuple[date, date]:
    start = date.today() + timedelta(days=60)
    return start, start + timedelta(days=4)
