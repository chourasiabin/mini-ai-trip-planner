"""LangGraph supervisor + destination/flight/hotel/activity agents.

Flow: the supervisor inspects shared state, logs its routing reason, and
dispatches to whichever agent's output is still missing. When everything is
present the composer builds a day-by-day itinerary (totals computed in
code), then an approval node pauses with interrupt() so a human can approve
or ask for a change ("cheaper hotel please" re-runs only the hotel agent).
Command(resume=...) + the checkpointer carry state across the pause.

Routing is rule-based and deterministic offline (see rule_based_next); an
LLM router can be layered on for ambiguous change requests when Bedrock is
configured, which is exactly the Week 2 comparison exercise.
"""
from __future__ import annotations

import logging
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app import tools
from app.agents.parsing import parse_request
from app.guardrails import check_input
from app.schemas import (
    ActivityOption,
    DayPlan,
    DestinationInfo,
    FlightOption,
    HotelOption,
    Itinerary,
    TripRequest,
)

logger = logging.getLogger(__name__)
MAX_STEPS = 25


class TripState(TypedDict, total=False):
    request_text: str
    request: dict
    destination: dict
    flight: dict
    hotel: dict
    activities: list[dict]
    itinerary: dict
    itinerary_text: str
    status: str  # planning | needs_info | awaiting_approval | approved | blocked
    message: str
    route_log: list[str]
    hotel_max_nightly_usd: float
    exclude_hotel_id: str
    steps: int
    _next: str


def _request(state: TripState) -> TripRequest:
    return TripRequest.model_validate(state["request"])


def rule_based_next(state: TripState) -> tuple[str, str]:
    """Return (next_node, reason). Pure function: easy to test and compare
    against LLM routing."""
    request = _request(state)
    if request.unsupported:
        return "ask_user", f"unsupported {', '.join(request.unsupported)}"
    if request.missing_fields():
        return "ask_user", f"missing {', '.join(request.missing_fields())}"
    if not state.get("destination"):
        return "destination_agent", "destination info not gathered yet"
    if not state.get("flight"):
        return "flight_agent", "no flight selected yet"
    if not state.get("hotel"):
        return "hotel_agent", "no hotel selected yet"
    if not state.get("activities"):
        return "activity_agent", "no activities selected yet"
    if not state.get("itinerary"):
        return "composer", "all components present; composing itinerary"
    return "approval", "itinerary composed; awaiting human approval"


def supervisor_node(state: TripState) -> TripState:
    steps = state.get("steps", 0) + 1
    if steps > MAX_STEPS:
        return {"steps": steps, "status": "blocked",
                "message": "Stopped: too many routing steps (possible loop)."}
    next_node, reason = rule_based_next(state)
    logger.info("supervisor -> %s (%s)", next_node, reason)
    log = list(state.get("route_log", [])) + [f"{next_node}: {reason}"]
    return {"steps": steps, "route_log": log, "_next": next_node}  # type: ignore[typeddict-unknown-key]


def _route(state: TripState) -> str:
    if state.get("status") == "blocked":
        return END
    return state.get("_next", "ask_user")  # type: ignore[return-value]


def ask_user_node(state: TripState) -> TripState:
    request = _request(state)
    example = ("For example: '4 days in Lisbon from JFK, May 10 to May 14 2027, "
               "2 people, under $3,000, we love food'.")
    if request.unsupported:
        return {"status": "needs_info",
                "message": f"I can't plan that as stated: unsupported "
                           f"{', '.join(request.unsupported)}. I won't quietly "
                           f"substitute a different trip. {example}"}
    missing = ", ".join(request.missing_fields())
    return {"status": "needs_info",
            "message": f"I need a bit more information: please provide {missing}. "
                       f"{example}"}


def destination_agent(state: TripState) -> TripState:
    info = tools.get_destination(_request(state).destination)
    return {"destination": info.model_dump(mode="json")}


def flight_agent(state: TripState) -> TripState:
    request = _request(state)
    options = tools.search_flights(request.origin_airport, request.destination,
                                   request.start_date, request.end_date, request.travellers)
    # Prefer non-stop within reason; deterministic choice, cheapest non-stop first.
    options.sort(key=lambda f: (f.stops, f.price_usd))
    return {"flight": options[0].model_dump(mode="json")}


def hotel_agent(state: TripState) -> TripState:
    request = _request(state)
    options = tools.search_hotels(request.destination, request.start_date, request.end_date,
                                  max_nightly_usd=state.get("hotel_max_nightly_usd"))
    exclude = state.get("exclude_hotel_id")
    candidates = [h for h in options if h.id != exclude] or options
    nights = request.nights or 4

    def score(hotel: HotelOption) -> tuple:
        tag_bonus = len(set(hotel.tags) & set(request.interests))
        return (-tag_bonus, hotel.total_usd(nights))

    best = min(candidates, key=score)
    return {"hotel": best.model_dump(mode="json")}


def activity_agent(state: TripState) -> TripState:
    request = _request(state)
    options = tools.search_activities(request.destination, request.interests)
    chosen = options[:3]
    return {"activities": [a.model_dump(mode="json") for a in chosen]}


def composer_node(state: TripState) -> TripState:
    request = _request(state)
    destination = DestinationInfo.model_validate(state["destination"])
    flight = FlightOption.model_validate(state["flight"])
    hotel = HotelOption.model_validate(state["hotel"])
    activities = [ActivityOption.model_validate(a) for a in state["activities"]]
    nights = request.nights or 4
    days: list[DayPlan] = []
    for day in range(1, nights + 1):
        if day == 1:
            items = [f"Arrive in {destination.name}, check in at {hotel.name}",
                     "Easy evening walk and dinner near the hotel"]
            title = "Arrival"
        elif day == nights:
            items = ["Slow morning, souvenirs, check out",
                     f"Flight home to {request.origin_airport}"]
            title = "Departure"
        else:
            activity = activities[(day - 2) % len(activities)]
            items = [activity.name, activity.description or "Free time to explore"]
            title = activity.category.title()
        days.append(DayPlan(day=day, title=title, items=items))
    itinerary = Itinerary(request=request, destination=destination, flight=flight,
                          hotel=hotel, activities=activities, days=days)
    return {"itinerary": itinerary.model_dump(mode="json"),
            "itinerary_text": itinerary.render(), "status": "awaiting_approval"}


def approval_node(state: TripState) -> TripState:
    """Pause for human approval; resume value is the human's reply."""
    reply = interrupt({
        "question": "Approve this itinerary, or tell me what to change "
                    "(e.g. 'cheaper hotel please')?",
        "itinerary": state.get("itinerary_text", ""),
    })
    text = str(reply).strip().lower()
    if text in {"approve", "approved", "yes", "ok", "looks good", ""}:
        return {"status": "approved", "message": "Itinerary approved. (Practice project: "
                "nothing was booked; prices are mock data.)"}
    if "cheaper" in text and "hotel" in text:
        current = HotelOption.model_validate(state["hotel"])
        request = _request(state)
        alternatives = tools.search_hotels(
            request.destination, request.start_date, request.end_date,
            max_nightly_usd=current.nightly_usd - 1)
        if not alternatives:
            return {"status": "planning",
                    "message": f"{current.name} is already the cheapest mock "
                               "hotel for this trip, so I kept it."}
        return {"hotel": {}, "itinerary": {}, "status": "planning",
                "exclude_hotel_id": current.id,
                "hotel_max_nightly_usd": max(current.nightly_usd - 1, 1),
                "message": f"Looking for a cheaper hotel than {current.name}."}
    if "activit" in text or "food" in text:
        return {"activities": [], "itinerary": {}, "status": "planning",
                "message": "Re-running the activity agent."}
    if "flight" in text:
        return {"flight": {}, "itinerary": {}, "status": "planning",
                "message": "Re-running the flight agent."}
    return {"status": "approved",
            "message": f"Noted: '{reply}'. Keeping the current itinerary (practice project)."}


def _after_approval(state: TripState) -> str:
    return END if state.get("status") == "approved" else "supervisor"


def build_graph(checkpointer=None):
    graph = StateGraph(TripState)
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("ask_user", ask_user_node)
    graph.add_node("destination_agent", destination_agent)
    graph.add_node("flight_agent", flight_agent)
    graph.add_node("hotel_agent", hotel_agent)
    graph.add_node("activity_agent", activity_agent)
    graph.add_node("composer", composer_node)
    graph.add_node("approval", approval_node)

    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges("supervisor", _route, {
        "ask_user": "ask_user",
        "destination_agent": "destination_agent",
        "flight_agent": "flight_agent",
        "hotel_agent": "hotel_agent",
        "activity_agent": "activity_agent",
        "composer": "composer",
        "approval": "approval",
        END: END,
    })
    for agent in ["destination_agent", "flight_agent", "hotel_agent",
                  "activity_agent", "composer"]:
        graph.add_edge(agent, "supervisor")
    graph.add_edge("ask_user", END)
    graph.add_conditional_edges("approval", _after_approval,
                                {"supervisor": "supervisor", END: END})
    return graph.compile(checkpointer=checkpointer or InMemorySaver())


class TripPlanner:
    """Small facade over the graph for scripts and tests."""

    def __init__(self):
        self.graph = build_graph()
        self._counter = 0

    def start(self, request_text: str, thread_id: str | None = None) -> tuple[str, dict]:
        guard = check_input(request_text)
        self._counter += 1
        thread_id = thread_id or f"trip-{self._counter}"
        if not guard.allowed:
            return thread_id, {"status": "blocked",
                               "message": "I can't help with that request."}
        request = parse_request(guard.text)
        state = self.graph.invoke(
            {"request_text": guard.text, "request": request.model_dump(mode="json"),
             "status": "planning", "route_log": [], "steps": 0},
            config={"configurable": {"thread_id": thread_id}},
        )
        return thread_id, state

    def resume(self, thread_id: str, reply: str) -> dict:
        return self.graph.invoke(
            Command(resume=reply), config={"configurable": {"thread_id": thread_id}}
        )
