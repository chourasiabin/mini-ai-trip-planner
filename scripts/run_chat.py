"""Chat with the planner in the terminal.

Interactive:      python -m scripts.run_chat
One request:      python -m scripts.run_chat --request "4 days in Lisbon from JFK, May 10 to May 14 2027, 2 people, under $3,000, we love food"
Scripted demo:    python -m scripts.run_chat --demo
Policy question:  python -m scripts.run_chat --ask "Does Tagus View charge a resort fee?"
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agents.graph import TripPlanner  # noqa: E402
from app.qa import answer_question  # noqa: E402

DEMO_REQUEST = ("4 days in Lisbon from JFK, May 10 to May 14 2027, "
                "2 people, under $3,000, we love food and walking")


def _show(state: dict) -> None:
    if state.get("itinerary_text"):
        print(state["itinerary_text"])
        print()
    if state.get("message"):
        print(state["message"])
    if state.get("route_log"):
        print("\nSupervisor routes:")
        for entry in state["route_log"]:
            print(f"  - {entry}")


def run_demo() -> int:
    planner = TripPlanner()
    print(f"You: {DEMO_REQUEST}\n")
    thread_id, state = planner.start(DEMO_REQUEST)
    _show(state)
    print("\nYou: cheaper hotel please\n")
    state = planner.resume(thread_id, "cheaper hotel please")
    _show(state)
    print("\nYou: approve\n")
    state = planner.resume(thread_id, "approve")
    print(state.get("message", ""))
    print(f"Final status: {state.get('status')}")
    return 0 if state.get("status") == "approved" else 1


def run_request(request: str) -> int:
    planner = TripPlanner()
    thread_id, state = planner.start(request)
    _show(state)
    if state.get("status") == "awaiting_approval" or "__interrupt__" in state:
        reply = input("\nApprove, or tell me what to change: ").strip() or "approve"
        state = planner.resume(thread_id, reply)
        _show(state)
        if "__interrupt__" in state:
            reply = input("\nApprove, or tell me what to change: ").strip() or "approve"
            state = planner.resume(thread_id, reply)
            print(state.get("message", ""))
    return 0


def run_interactive() -> int:
    print("Mini AI Trip Planner (practice project, mock data). Type 'quit' to exit.")
    print(f"Try: {DEMO_REQUEST}")
    print("Or ask a policy question starting with 'ask:'\n")
    while True:
        try:
            text = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if text.lower() in {"quit", "exit"}:
            return 0
        if not text:
            continue
        if text.lower().startswith("ask:"):
            answer = answer_question(text[4:].strip())
            print(f"\n{answer.text}")
            if answer.mode == "refusal":
                print("(Tip: add GEMINI_API_KEY or GROQ_API_KEY to .env to "
                      "enable general-knowledge answers.)")
            print()
            continue
        run_request(text)
        print()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="run the scripted demo")
    parser.add_argument("--request", help="run a single trip request")
    parser.add_argument("--ask", help="ask a policy question")
    args = parser.parse_args()
    if args.demo:
        return run_demo()
    if args.ask:
        answer = answer_question(args.ask)
        print(answer.text)
        if answer.mode == "refusal":
            print("(Tip: add GEMINI_API_KEY or GROQ_API_KEY to .env to "
                  "enable general-knowledge answers.)")
        return 0
    if args.request:
        return run_request(args.request)
    return run_interactive()


if __name__ == "__main__":
    raise SystemExit(main())
