# Mini AI Trip Planner — Practice Project

A personal learning project that rebuilds the *patterns* of an AI trip planner
end to end: hybrid retrieval, a LangGraph supervisor with specialist agents,
mock supplier APIs behind an MCP server, a reliability layer, human approval,
and eval gates in CI.

> **Practice project, mock data.** All hotels, flights, prices, and policies
> here are fictional. Every number in this README was measured on this
> project's own small golden sets. Nothing here is any company's internal
> system or metrics.

It runs **fully offline with no API keys**: local dense embeddings + BM25,
deterministic routing/parsing, extractive cited answers, and trip planning
for **any destination** (the mock catalog deterministically generates
fictional hotels/activities/flights for the stated city; Lisbon keeps its
hand-written catalog). Amazon Bedrock, Pinecone, RAGAS, and LangSmith are
optional integrations, disabled unless configured in `.env`
(see `.env.example`).

Questions have two modes: travel/policy questions answer **only from the
docs, with citations**; questions the docs cannot answer fall back to a
configured general-knowledge LLM (`GEMINI_API_KEY` or `GROQ_API_KEY`, free
tiers work), clearly labelled and uncited. With no key configured, those
questions get an honest refusal instead of a guess.

## Quick start (Windows, PowerShell, VS Code)

```powershell
git clone https://github.com/chourasiabin/mini-ai-trip-planner.git
cd mini-ai-trip-planner
code .
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m pytest -q
python -m scripts.run_chat --demo
```

If PowerShell blocks activation scripts, run once:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then activate again.
If `py -3.11` is not found, install Python 3.11+ from python.org and tick
"Add python.exe to PATH", or use `py -3.12 -m venv .venv`.

Then try:

```powershell
# Interactive chat
python -m scripts.run_chat

# One request (you will be asked to approve or change the itinerary)
python -m scripts.run_chat --request "4 days in Lisbon from JFK, May 10 to May 14 2027, 2 people, under $3,000, we love food and walking"

# Any destination (mock hotels/activities are generated for the city)
python -m scripts.run_chat --request "4 days in Chicago from DFW, Dec 26 2026 to Jan 3 2027, 1 person, under $2,000"

# Policy Q&A with citations
python -m scripts.run_chat --ask "Does Tagus View charge a resort fee?"

# General question (needs GEMINI_API_KEY or GROQ_API_KEY in .env)
python -m scripts.run_chat --ask "Who wrote Pride and Prejudice?"

# Evals
python -m evals.eval_retrieval --verbose
python -m evals.eval_tools --calls 300
python -m evals.eval_answers --limit 15 --gate

# Mock supplier API (http://localhost:8000/docs) — separate terminal
uvicorn app.suppliers.mock_api:app --port 8000

# MCP server over Streamable HTTP (http://localhost:8001/mcp) — separate terminal
python -m app.mcp_server.server
# Then inspect it: npx @modelcontextprotocol/inspector
```

macOS/Linux: same commands, except `python3 -m venv .venv` and
`source .venv/bin/activate`.

Docker (optional): `docker compose up --build` runs the mock suppliers on
port 8000 and the MCP server on port 8001.

## Architecture

```mermaid
flowchart TD
    U[User request] --> G[Guardrails: prompt-attack + PII masking]
    G --> S[LangGraph supervisor<br/>logs routing reason]
    S --> D[Destination agent]
    S --> F[Flight agent]
    S --> H[Hotel agent]
    S --> A[Activity agent]
    D & F & H & A --> T[Tool layer<br/>validate args + records]
    T --> R[Reliability: retries, attempt timeout,<br/>deadline budget, circuit breaker]
    R --> M[Mock suppliers<br/>FastAPI + chaos, or in-process]
    S --> C[Composer<br/>totals computed in code]
    C --> AP[Approval interrupt<br/>human approves or requests change]
    AP -->|cheaper hotel please| S
    AP -->|approve| END[Final itinerary]
    Q[Policy question] --> HR[Hybrid retrieval<br/>dense + BM25, alpha, rerank]
    HR --> QA[Cited answer or refusal]
    MCP[MCP server<br/>Streamable HTTP] --> T
    MCP --> QA
```

## What's inside

| Area | Files | Notes |
|---|---|---|
| Retrieval | `app/retrieval/` | Section chunking (`hotel-casa-alfama#fees`), hand-written BM25, local hashing dense embeddings with synonyms, hybrid alpha blending, deterministic reranker, optional Pinecone adapter |
| Data | `data/docs/`, `data/golden_set.jsonl` | 8 fictional docs, 37 chunks, 50 labeled retrieval queries (incl. typos, airport codes, two-hotel comparisons), 15 answer questions |
| Agents | `app/agents/graph.py` | LangGraph supervisor, 4 agents, composer, `interrupt()` approval, `Command(resume=...)`, checkpointer, route logging, `rule_based_next()` |
| Tools / MCP | `app/tools.py`, `app/mcp_server/server.py` | Argument + record validation, typed errors, 5 MCP tools over Streamable HTTP |
| Suppliers | `app/suppliers/` | FastAPI mock APIs with chaos (`MOCK_ERROR_RATE`, `MOCK_SLOW_RATE`) |
| Reliability | `app/reliability.py` | Retries for transient errors only, per-attempt timeout, deadline budget, circuit breaker; read-only calls only |
| QA / guardrails | `app/qa.py`, `app/guardrails.py`, `app/llm.py` | Answer only from sources with citations, refusal when unsupported, prompt-attack blocking, email/phone/card masking, optional Bedrock |
| Evals | `evals/` | Retrieval P@5/R@5/MRR, tool error rate + p95, answer citation/refusal gate (RAGAS/judge optional) |
| Ship it | `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml` | Offline CI job runs tests + retrieval/answer gates with no secrets on Python 3.11/3.12 |

## Measured results (practice project, mock data)

Measured locally on this repo's golden sets. Reproduce with the eval commands
above; your numbers should match exactly for retrieval/answers (deterministic)
and closely for tool latency.

### Retrieval — 50 labeled queries, alpha=0.5, candidates_before_rerank=20

| Method | Precision@5 | Recall@5 | MRR |
|---|---:|---:|---:|
| Dense-only | 0.236 | 1.000 | 0.960 |
| Hybrid | 0.236 | 1.000 | 0.977 |
| Hybrid + rerank | 0.236 | 1.000 | 0.980 |

Precision@5 looks low because most queries have only 1–2 relevant chunks, so
even perfect retrieval caps at 0.2–0.4; Recall@5 and MRR show the real gain:
hybrid beats dense-only on exact names/fees/codes, and reranking pushes the
correct section to rank 1 more often.

Tuning (hybrid+rerank): alpha 0.3 → MRR 0.970; alpha 0.5 → 0.980;
alpha 0.7 → 0.980. Candidates before rerank 10/20/30 → MRR 0.980 each on
this small set. Default kept at alpha=0.5, candidates=20. Beware overfitting
to 50 queries — treat these as directional.

### Tool reliability — 300 calls, error_rate=0.1, slow_rate=0.05, slow=0.6s

| Reliability | Error rate | p95 latency | Mean latency |
|---|---:|---:|---:|
| Off | 10.3% | 0.60s | 0.04s |
| On | 0.0% | 0.65s | 0.06s |

Retries absorb transient 503s; the deadline budget (1.5s) and per-attempt
timeout (0.5s) keep p95 close to the reliability-off number instead of
letting slow calls stack retries. Try harsher chaos:
`MOCK_ERROR_RATE=0.15 MOCK_SLOW_RATE=0.1 python -m evals.eval_tools --calls 300`
(PowerShell: set `$env:MOCK_ERROR_RATE="0.15"` first).

### Answer quality — 15 questions (12 answerable, 3 unanswerable)

| Metric | Score |
|---|---:|
| Citation accuracy | 1.000 |
| Refusal accuracy | 1.000 |
| Faithfulness proxy (offline token overlap) | 0.880 |
| Relevancy proxy (offline token overlap) | 0.843 |

RAGAS faithfulness/relevancy and an LLM-as-a-Judge rubric slot in when
`ragas` is installed and Bedrock is configured; until then the eval reports
them as skipped rather than inventing scores. Validate any judge against
your own 1–5 scores on the same answers and report agreement within 1 point.

### Tests

32 pytest tests, all offline: chunking/BM25/retrieval gate, parsing, graph
workflow incl. cheaper-hotel change, reliability (retry rules, deadline,
circuit breaker), QA citations/refusal/guardrails, tools and mock API.

## Demo script (3 minutes)

1. `python -m scripts.run_chat --demo` — full request, itinerary, supervisor
   routes, "cheaper hotel please" re-runs only the hotel agent
   (Casa Alfama $1,634 total → Baixa Central $1,490 total), then approve.
2. `python -m scripts.run_chat --ask "Does Tagus View charge a resort fee?"`
   — cited answer from `hotel-tagus-view#fees`.
3. `python -m evals.eval_retrieval --gate` and open a PR — CI blocks changes
   that drop retrieval/answer scores below the gate.

## Optional cloud integrations

Copy `.env.example` to `.env` (never commit `.env`) and set what you need:

- **Gemini / Groq** (general questions): `GEMINI_API_KEY` or `GROQ_API_KEY`
  in `.env`; no extra packages needed.
- **Bedrock**: `AWS_REGION` + `BEDROCK_MODEL_ID` (+ optional
  `BEDROCK_GUARDRAIL_ID`); `pip install boto3`. Answers then use the model
  with the same sources/citation instruction; routing and money math stay
  deterministic code.
- **Pinecone**: `PINECONE_API_KEY`; `pip install pinecone`; create a
  dotproduct-metric index, then `python -m scripts.ingest`.
- **LangSmith**: `LANGSMITH_TRACING=true` + `LANGSMITH_API_KEY`;
  `pip install langsmith`. LangGraph runs are then traced automatically.
- **Supplier HTTP mode**: start the mock API, set
  `SUPPLIER_BASE_URL=http://localhost:8000`, and tools/MCP call it over HTTP
  (this is how docker-compose wires the two services).

## Design decisions worth explaining

- **Totals are computed in code** from validated prices, never by an LLM.
- **Retry 503s, not 400s**; only read-only tool calls are retried.
- **Deadline budget protects p95**; retries stop when the budget is spent.
- **Missing dates trigger a question**, not invented dates.
- **Travel answers cite chunk IDs or refuse**; general questions use a
  labelled LLM fallback, never fake citations. Guardrails run before any
  model call.
- **Stated destinations are honoured**; missing destination/dates trigger a
  question, never a silently substituted trip.
- **Offline-first**: every core behavior is testable in CI with no secrets;
  cloud pieces are adapters behind the same interfaces.

## Limitations

- Local embeddings/reranker are deterministic stand-ins, not production models.
- Routing/parsing is rule-based offline; LLM routing is an optional layer.
- Mock suppliers and prices are fictional; nothing is booked.
- MCP server is local-only (no OAuth yet — a stretch exercise).
- Docker/cloud paths are provided but should be verified in your environment.

## Learning log

Keep `LEARNINGS.md` updated: 3 lines a day — what you built, what broke,
what you'd say about it in an interview.
