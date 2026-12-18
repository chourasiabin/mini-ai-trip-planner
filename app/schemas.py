"""Typed models for trips, tool inputs/outputs, and the itinerary.

All supplier records are validated with these models before the agents see
them, so malformed mock-supplier data fails loudly instead of silently
entering an itinerary. Money totals are computed in code (see
``Itinerary.total_usd``), never estimated by a language model.
"""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field, field_validator


class TripRequest(BaseModel):
    destination: str = ""
    origin_airport: str = "JFK"
    start_date: date | None = None
    end_date: date | None = None
    travellers: int = Field(default=2, ge=1, le=12)
    budget_usd: float | None = Field(default=None, gt=0)
    interests: list[str] = Field(default_factory=list)
    # Things the user stated that this practice planner cannot do (e.g. a
    # destination other than Lisbon). Non-empty means: clarify, never
    # silently substitute a default and plan a different trip.
    unsupported: list[str] = Field(default_factory=list)
    raw_text: str = ""

    @property
    def nights(self) -> int | None:
        if self.start_date and self.end_date:
            return max((self.end_date - self.start_date).days, 0)
        return None

    def missing_fields(self) -> list[str]:
        missing = []
        if not self.start_date or not self.end_date:
            missing.append("travel dates")
        if not self.destination:
            missing.append("destination")
        return missing


class FlightOption(BaseModel):
    id: str
    airline: str
    origin: str
    destination: str
    depart_date: date
    return_date: date
    price_usd: float = Field(ge=0)  # total for all travellers
    stops: int = Field(ge=0)
    duration_hours: float = Field(gt=0)


class HotelOption(BaseModel):
    id: str
    name: str
    neighbourhood: str
    nightly_usd: float = Field(ge=0)
    resort_fee_usd_per_night: float = Field(default=0, ge=0)
    rating: float = Field(ge=0, le=5)
    tags: list[str] = Field(default_factory=list)

    def total_usd(self, nights: int) -> float:
        return round((self.nightly_usd + self.resort_fee_usd_per_night) * nights, 2)


class ActivityOption(BaseModel):
    id: str
    name: str
    category: str
    price_usd_per_person: float = Field(ge=0)
    duration_hours: float = Field(gt=0)
    description: str = ""


class DestinationInfo(BaseModel):
    name: str
    summary: str
    neighbourhoods: list[str]
    tips: list[str]


class DayPlan(BaseModel):
    day: int
    title: str
    items: list[str]


class Itinerary(BaseModel):
    request: TripRequest
    destination: DestinationInfo
    flight: FlightOption
    hotel: HotelOption
    activities: list[ActivityOption]
    days: list[DayPlan]

    @field_validator("activities")
    @classmethod
    def _at_least_one_activity(cls, v: list[ActivityOption]) -> list[ActivityOption]:
        if not v:
            raise ValueError("itinerary needs at least one activity")
        return v

    @property
    def nights(self) -> int:
        return self.request.nights or 4

    @property
    def hotel_total_usd(self) -> float:
        return self.hotel.total_usd(self.nights)

    @property
    def activities_total_usd(self) -> float:
        return round(
            sum(a.price_usd_per_person for a in self.activities) * self.request.travellers, 2
        )

    @property
    def total_usd(self) -> float:
        """Deterministic total, computed in code from validated prices."""
        return round(self.flight.price_usd + self.hotel_total_usd + self.activities_total_usd, 2)

    @property
    def within_budget(self) -> bool | None:
        if self.request.budget_usd is None:
            return None
        return self.total_usd <= self.request.budget_usd

    def render(self) -> str:
        lines = [
            f"Trip to {self.destination.name} for {self.request.travellers} traveller(s)",
            f"Dates: {self.request.start_date} to {self.request.end_date} ({self.nights} nights)",
            f"Flight: {self.flight.airline} {self.flight.origin}->{self.flight.destination} "
            f"({self.flight.stops} stop(s), ${self.flight.price_usd:,.2f})",
            f"Hotel: {self.hotel.name} ({self.hotel.neighbourhood}), "
            f"${self.hotel.nightly_usd:,.2f}/night + ${self.hotel.resort_fee_usd_per_night:,.2f} "
            f"resort fee = ${self.hotel_total_usd:,.2f}",
            "Activities: " + ", ".join(a.name for a in self.activities)
            + f" (${self.activities_total_usd:,.2f})",
            "",
        ]
        for day in self.days:
            lines.append(f"Day {day.day}: {day.title}")
            lines.extend(f"  - {item}" for item in day.items)
        lines.append("")
        budget_note = ""
        if self.within_budget is True:
            budget_note = f" (within your ${self.request.budget_usd:,.0f} budget)"
        elif self.within_budget is False:
            budget_note = f" (over your ${self.request.budget_usd:,.0f} budget)"
        lines.append(f"Estimated total (mock prices): ${self.total_usd:,.2f}{budget_note}")
        return "\n".join(lines)
