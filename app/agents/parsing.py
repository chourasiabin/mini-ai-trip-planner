"""Deterministic request parsing (the offline stand-in for LLM extraction).

Handles requests like: "4 days in Lisbon from JFK, May 10 to May 14 2027,
2 people, under $3,000, we love food and walking".

No silent defaults for things the user actually stated: an unsupported
destination (this practice catalog only covers Lisbon) is reported in
``TripRequest.unsupported`` so the planner asks instead of quietly planning
a different trip. Missing dates/destination are likewise reported back.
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
SUPPORTED_DESTINATION = "Lisbon"
# Cities the parser recognises by name so it can refuse them explicitly
# instead of substituting Lisbon. Anything else after "in"/"to" is caught
# by the generic pattern in _unsupported_destination().
KNOWN_UNSUPPORTED = [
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


def _unsupported_destination(lowered: str) -> str | None:
    """Return the stated destination if it isn't Lisbon, else None."""
    for city in KNOWN_UNSUPPORTED:
        if re.search(rf"\b{re.escape(city)}\b", lowered):
            return city.title()
    # Airport-code route: "ord to dfw" (LIS is Lisbon and handled earlier).
    route = re.search(r"\b[a-z]{3}\s+to\s+([a-z]{3})\b", lowered)
    if route and route.group(1) != "lis":
        return route.group(1).upper()
    # Generic "in <place>" / "to <place>", skipping verbs like "to fly".
    for match in re.finditer(r"\b(?:in|to|visit|visiting)\s+([a-z][a-z']*)", lowered):
        place = match.group(1)
        if place in _NOT_A_PLACE or place in MONTHS:
            continue
        return place.title()
    return None


def parse_request(text: str) -> TripRequest:
    lowered = text.lower()
    unsupported: list[str] = []
    if "lisbon" in lowered or re.search(r"\blis\b", lowered):
        destination = SUPPORTED_DESTINATION
    else:
        stated = _unsupported_destination(lowered)
        destination = ""
        if stated:
            unsupported.append(
                f"destination '{stated}' (this practice planner only covers Lisbon)")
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
        unsupported=unsupported,
        raw_text=text,
    )
