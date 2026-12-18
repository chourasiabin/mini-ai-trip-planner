"""MCP server exposing the trip-planner tools over Streamable HTTP.

Run:  python -m app.mcp_server.server        (http://localhost:8001/mcp)
Test: npx @modelcontextprotocol/inspector   (connect with Streamable HTTP)

Each tool validates arguments, calls the mock supplier through the
reliability layer, validates every record, and returns typed data or a
typed error. Tools are read-only, which is why automatic retries are safe.
Note: OAuth 2.1 authorization for the MCP server is a stretch exercise;
this practice server is for local use only.
"""
from __future__ import annotations

import os
from datetime import date

from mcp.server.fastmcp import FastMCP

from app import tools
from app.qa import answer_question
from app.reliability import ValidationToolError

mcp = FastMCP("trip-planner-practice", host="127.0.0.1", port=8001)


def _parse_date(value: str, field: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationToolError(f"{field} must be an ISO date (YYYY-MM-DD)") from exc


@mcp.tool()
def get_destination(destination: str = "Lisbon") -> dict:
    """Get destination summary, neighbourhoods, and tips (mock data)."""
    return tools.get_destination(destination).model_dump(mode="json")


@mcp.tool()
def search_flights(origin: str, destination: str, start_date: str, end_date: str,
                   travellers: int = 2) -> list[dict]:
    """Search mock flights. Dates are ISO format YYYY-MM-DD."""
    options = tools.search_flights(origin, destination, _parse_date(start_date, "start_date"),
                                   _parse_date(end_date, "end_date"), travellers)
    return [o.model_dump(mode="json") for o in options]


@mcp.tool()
def search_hotels(destination: str, start_date: str, end_date: str,
                  max_nightly_usd: float | None = None) -> list[dict]:
    """Search mock hotels. Dates are ISO format YYYY-MM-DD."""
    options = tools.search_hotels(destination, _parse_date(start_date, "start_date"),
                                  _parse_date(end_date, "end_date"), max_nightly_usd)
    return [o.model_dump(mode="json") for o in options]


@mcp.tool()
def search_activities(destination: str, interests: list[str] | None = None) -> list[dict]:
    """Search mock activities, optionally filtered by interests like food/walking."""
    options = tools.search_activities(destination, interests or [])
    return [o.model_dump(mode="json") for o in options]


@mcp.tool()
def answer_policy_question(question: str) -> dict:
    """Answer a hotel/policy question only from the practice travel documents, with citations."""
    answer = answer_question(question)
    return {"answer": answer.text, "citations": answer.citations, "refused": answer.refused}


def main() -> None:
    port = int(os.getenv("MCP_PORT", "8001"))
    mcp.settings.port = port
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
