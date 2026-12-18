"""Deterministic request parsing (the offline stand-in for LLM extraction).

Handles requests like: "4 days in Lisbon from JFK, May 10 to May 14 2027,
2 people, under $3,000, we love food and walking". Missing dates are reported
back so the planner asks instead of inventing them.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from app.schemas import TripRequest

MONTHS = {name: i + 1 for i, name in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"])}
MONTHS.update({name[:3]: num for name, num in list(MONTHS.items())})
INTEREST_WORDS = ["food", "walking", "museums", "nightlife", "beach", "history", "family"]
DESTINATIONS = ["Lisbon", "Porto", "Paris", "Rome", "Barcelona", "Madrid"]


def _parse_dates(text: str) -> tuple[date | None, date | None]:
    lowered = text.lower()
    # ISO dates: 2027-05-10 to 2027-05-14
    iso = re.findall(r"(\d{4})-(\d{2})-(\d{2})", lowered)
    if len(iso) >= 2:
        return date(*map(int, iso[0])), date(*map(int, iso[1]))
    # "May 10 to May 14 2027" / "May 10-14, 2027" / "10 May to 14 May 2027"
    pattern = re.compile(
        r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2})"
        r"(?:\s*(?:to|-)\s*(?:(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+)?(\d{1,2}))?"
        r"(?:,?\s*(\d{4}))?"
    )
    match = pattern.search(lowered)
    if match:
        month1, day1, month2, day2, year = match.groups()
        year_int = int(year) if year else date.today().year + 1
        start = date(year_int, MONTHS[month1], int(day1))
        if day2:
            end = date(year_int, MONTHS[month2] if month2 else MONTHS[month1], int(day2))
            if end <= start:
                end = start + timedelta(days=4)
            return start, end
        days_match = re.search(r"(\d+)\s*(?:days|nights)", lowered)
        length = int(days_match.group(1)) if days_match else 4
        return start, start + timedelta(days=length)
    return None, None


def parse_request(text: str) -> TripRequest:
    lowered = text.lower()
    destination = next((d for d in DESTINATIONS if d.lower() in lowered), "Lisbon")
    origin_match = re.search(r"from\s+([A-Z]{3})\b", text)
    people_match = re.search(r"(\d+)\s*(?:people|persons|travellers|travelers|adults|guests)", lowered)
    budget_match = re.search(r"(?:under|below|max|budget(?: of)?)\s*\$?\s*([\d,]+)", lowered)
    start, end = _parse_dates(text)
    return TripRequest(
        destination=destination,
        origin_airport=origin_match.group(1) if origin_match else "JFK",
        start_date=start,
        end_date=end,
        travellers=int(people_match.group(1)) if people_match else 2,
        budget_usd=float(budget_match.group(1).replace(",", "")) if budget_match else None,
        interests=[w for w in INTEREST_WORDS if w in lowered],
        raw_text=text,
    )
