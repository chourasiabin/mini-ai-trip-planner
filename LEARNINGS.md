# LEARNINGS

Three lines a day: what you built/read, what broke, what you'd say about it in
an interview. By Week 4 this file is your interview prep.

## Week 1 — Hybrid retrieval
- Day 1 (chunking):
- Day 2 (BM25):
- Day 3 (Pinecone / hybrid index):
- Day 4 (measure dense vs hybrid vs rerank):
- Day 5 (golden set + tuning):

## Week 2 — LangGraph supervisor and agents
- Day 1 (state and graph):
- Day 2 (offline graph test):
- Day 3 (run it for real):
- Day 4 (human in the loop): Probed the chat out-of-scope ("4 days in chicago
  from dfw, dec 26 2026 to jan 3 2027, 1 person") and it silently substituted
  defaults: Lisbon, JFK, 2 travellers, 4 nights. Classic agent failure mode —
  silent defaulting. Fix: stated-but-unsupported destinations now route to
  ask_user with an explicit clarification; lowercase airport codes, "1 person",
  and cross-year date ranges parse correctly. Covered by regression tests in
  tests/test_graph.py. Interview line: "I test agents out-of-scope; refusing
  clearly beats planning the wrong trip confidently." Follow-up: any stated
  destination is now planned as stated with deterministically generated mock
  hotels/activities, and general questions fall back to a labelled LLM
  (Gemini/Groq) while travel/policy answers stay cited-or-refuse.
- Day 5 (routing exercises):

## Week 3 — MCP tools and reliability
- Day 1 (chaos suppliers):
- Day 2 (MCP server):
- Day 3 (reliability off vs on):
- Day 4 (make p95 hold):
- Day 5 (harsher chaos / circuit breaker):

## Week 4 — Evals, guardrails, tracing, Docker, CI
- Day 1 (answer-quality gate):
- Day 2 (check the judge):
- Day 3 (guardrails):
- Day 4 (tracing):
- Day 5 (Docker and CI):
