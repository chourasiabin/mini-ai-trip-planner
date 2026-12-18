"""Deterministic request parsing (the offline stand-in for LLM extraction).

Handles requests like: "4 days in Lisbon from JFK, May 10 to May 14 2027,
2 people, under $3,000, we love food and walking".

No silent defaults for things the user actually stated: any stated
destination is planned as stated (the mock catalog generates fictional
hotels/activities for it), lowercase airport codes and cross-year dates
parse correctly, and missing dates/destination are reported back so the
planner asks instead of inventing them.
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
DEFAULT_DESTINATION = ""  # no default: ask when unstated
# Multi-word / common destinations recognised by name. Anything else after
# "in"/"to" is caught by the generic pattern in _stated_destination().
KNOWN_DESTINATIONS = [
    "lisbon",
    "new york", "san francisco", "los angeles", "las vegas", "new orleans",
    "chicago", "dallas", "houston", "denver", "seattle", "miami", "boston",
    "atlanta", "austin", "phoenix", "portland", "nashville", "orlando",
    "porto", "paris", "rome", "barcelona", "madrid", "london", "tokyo",
    "amsterdam", "berlin", "dublin", "toronto", "vancouver", "sydney",
]
_NOT_A_PLACE = {
    "go", "fly", "travel", "visit", "the", "a", "an", "my", "me", "be",
    "see", "do", "get", "take", "spend", "stay", "eat", "walk", "home",
}


def _parse_dates(text: str) -> tuple[date | None, date | None]:
    lowered = text.lower()
    # ISO dates: 2027-05-10 to 2027-05-14
    iso = re.findall(r"(\d{4})-(\d{2})-(\d{2})", lowered)
    if len(iso) >= 2:
        start, end = date(*map(int, iso[0])), date(*map(int, iso[1]))
        return (start, end) if end > start else (start, None)
    # "May 10 to May 14 2027" / "May 10-14, 2027" / "Dec 26 2026 to Jan 3 2027"
    month = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
    pattern = re.compile(
        month + r"\s+(\d{1,2})(?:,?\s*(\d{4}))?"
        r"(?:\s*(?:to|-)\s*(?:" + month + r"\s+)?(\d{1,2})(?:,?\s*(\d{4}))?)?"
    )
    match = pattern.search(lowered)
    if not match:
        return None, None
    month1, day1, year1, month2, day2, year2 = match.groups()
    start_month, end_month = MONTHS[month1], MONTHS[month2] if month2 else MONTHS[month1]
    if day2:
        # Resolve years: explicit years win; a lone end year with an earlier
        # end month means the trip crosses New Year (Dec 26 to Jan 3 2027
        # starts in 2026), and vice versa for a lone start year.
        if year1 and year2:
            start_year, end_year = int(year1), int(year2)
        elif year2:
            end_year = int(year2)
            start_year = end_year - 1 if end_month < start_month else end_year
        elif year1:
            start_year = int(year1)
            end_year = start_year + 1 if end_month < start_month else start_year
        else:
            start_year = date.today().year + 1
            end_year = start_year + 1 if end_month < start_month else start_year
        start = date(start_year, start_month, int(day1))
        end = date(end_year, end_month, int(day2))
        # An end on/before the start is a clarification, not a silent +4 days.
        return (start, end) if end > start else (start, None)
    start = date(int(year1) if year1 else date.today().year + 1,
                 start_month, int(day1))
    days_match = re.search(r"(\d+)\s*(?:days|nights)", lowered)
    length = int(days_match.group(1)) if days_match else 4
    return start, start + timedelta(days=length)


def _stated_destination(lowered: str) -> str:
    """Return the destination the user stated, or "" if none was stated."""
    for city in KNOWN_DESTINATIONS:
        if re.search(rf"\b{re.escape(city)}\b", lowered):
            return city.title()
    if re.search(r"\blis\b", lowered):
        return "Lisbon"
    # Airport-code route: "ord to dfw".
    route = re.search(r"\b[a-z]{3}\s+to\s+([a-z]{3})\b", lowered)
    if route:
        return route.group(1).upper()
    # Generic "in <place>" / "to <place>", skipping verbs like "to fly".
    for match in re.finditer(
            r"\b(?:in|to|visit|visiting)\s+([a-z][a-z' -]*?)"
            r"(?=\s+(?:from|for|with|under|on|in|what|please)\b|,|\d|$)", lowered):
        place = match.group(1).strip()
        if not place or place.split()[0] in _NOT_A_PLACE or place in MONTHS:
            continue
        return place.upper() if len(place) == 3 else place.title()
    return ""


def parse_request(text: str) -> TripRequest:
    lowered = text.lower()
    destination = _stated_destination(lowered)
    origin_match = re.search(r"from\s+([a-z]{3})\b", lowered)
    if not origin_match:
        route = re.search(r"\b([a-z]{3})\s+to\s+[a-z]{3}\b", lowered)
        origin_match = route
    people_match = re.search(
        r"(\d+)\s*(?:people|person|persons|travellers|travelers|adults|guests)", lowered)
    budget_match = re.search(r"(?:under|below|max|budget(?: of)?)\s*\$?\s*([\d,]+)", lowered)
    start, end = _parse_dates(text)
    return TripRequest(
        destination=destination,
        origin_airport=origin_match.group(1).upper() if origin_match else "JFK",
        start_date=start,
        end_date=end,
        travellers=int(people_match.group(1)) if people_match else 2,
        budget_usd=float(budget_match.group(1).replace(",", "")) if budget_match else None,
        interests=[w for w in INTEREST_WORDS if w in lowered],
        raw_text=text,
    )
