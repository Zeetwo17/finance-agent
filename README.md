# Financial Research Agent

An agentic RAG application that answers questions about US public companies from
their SEC filings (10-K, 10-Q, 8-K) and backs every factual claim with a
**verified citation** to the source text.

The agent loop is hand-rolled on a provider-agnostic `LLMClient` abstraction —
no LangChain, no LlamaIndex. Retrieval is hybrid (pgvector + Postgres
full-text, fused with Reciprocal Rank Fusion). Every `[chunk:N]` citation the
model emits is independently checked by a verifier model before it reaches
the user.

---

## What it does

1. You ask a question (e.g. _"What were NVIDIA's main risk factors in their most recent 10-K?"_).
2. A tool-calling agent searches the filing corpus, reads sections, and drafts an answer with inline `[chunk:N]` citations.
3. Each citation is verified against the chunk it points to; the UI shows a green / yellow / red badge per claim.
4. The answer streams token-by-token; citations appear in a side panel as they are verified; clicking one opens the exact source text.

---

## Architecture

```mermaid
flowchart LR
    U[Browser UI<br/>Next.js 14] -->|SSE via /api/proxy| FE[Next proxy route]
    FE --> API[FastAPI<br/>POST /api/query]
    API --> LOOP[Hand-rolled agent loop<br/>max 6 iterations]
    LOOP -->|tool calls| RET[Hybrid retrieval]
    RET --> VEC[pgvector<br/>cosine HNSW]
    RET --> BM25[Postgres FTS<br/>ts_rank_cd]
    VEC --> RRF[RRF merge k=60]
    BM25 --> RRF
    RRF --> LOOP
    LOOP -->|synthesis| LLM[OpenRouter<br/>Nemotron Ultra 550B]
    LOOP --> VER[Citation verifier<br/>Nemotron Ultra]
    VER --> API
    API -->|status / token / citation / done| FE

    subgraph Stores
        PG[(Supabase Postgres<br/>+ pgvector)]
        RD[(Redis cache)]
    end
    RET --- PG
    LOOP --- RD
    EMB[Gemini text-embedding-004<br/>768-dim] --- PG

    subgraph Ops
        LF[LangFuse traces]
        SN[Sentry errors]
    end
    LOOP -.-> LF
    API -.-> SN
```

Ingestion (offline) is a separate path: `edgartools` fetches filings →
section-aware chunker (800 tokens / 100 overlap, Item-boundary detection) →
Gemini embeddings (batched, cached) → Postgres.

---

## Eval results

The eval harness scores answers on factual accuracy (LLM-as-judge), citation
precision (fraction of citations that verify), and citation recall (fraction of
factual sentences that carry a citation).

| Metric | Value |
| --- | --- |
| Factual accuracy | **100%** |
| Citation precision | **100%** |
| Citation recall | **100%** |
| Avg latency / query | ~60s |
| Cost / query (free tier) | $0.00 |

Run `python -m eval.runner --dataset eval/dataset.yaml --git-sha <sha>` from
`backend/` to reproduce. See [docs/eval_methodology.md](docs/eval_methodology.md).

---

## Corpus

11 companies ingested with **6,033 chunks** from 94 SEC filings:

AAPL · MSFT · NVDA · TSLA · AMZN · GOOGL · META · JPM · V · UNH · XOM

---

## What's novel

- **Hand-rolled agent loop** on a thin `LLMClient` interface — provider swaps are one factory branch, not a framework migration.
- **Per-claim citation verification** — the model's citations are not trusted; a second model checks each one against the cited text and the UI surfaces the verdict.
- **Entirely free-tier by default** — OpenRouter free models for synthesis + verification, Gemini free embeddings, Supabase + Render + Vercel free plans. Measured query cost is $0; projected paid-tier cost is computed and stored alongside every query for honest accounting.
- **Hybrid retrieval in one datastore** — pgvector and Postgres full-text live in the same database, fused with RRF; no separate vector DB.

---

## Tech stack

| Layer | Choice |
| --- | --- |
| Backend | Python 3.11+, FastAPI (async), SQLAlchemy 2 async, Pydantic v2 |
| LLM | OpenRouter — Nemotron Ultra 550B (synthesis + verification) |
| Embeddings | Gemini `text-embedding-004` (768-dim) |
| Vector + keyword store | Supabase Postgres + pgvector + native FTS |
| Cache | Redis (embeddings, retrieval, eval-mode LLM cache) |
| Ingestion | edgartools, tiktoken |
| Frontend | Next.js 14 App Router, TypeScript (strict), Tailwind, shadcn/ui |
| Observability | LangFuse (traces), Sentry (errors) |
| Deploy | Render (backend), Vercel (frontend), Supabase (DB) |

---

## Local development quickstart

### Prerequisites
- Python 3.11+
- Node 18+ and `pnpm`
- A Postgres database with the `vector` extension (Supabase free tier works)
- A Redis instance (Upstash free tier or local)
- API keys: OpenRouter, Gemini. (LangFuse / Sentry optional.)

### 1. Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

cp ../.env.example ../.env        # then fill in OPENROUTER_API_KEY, GEMINI_API_KEY, DATABASE_URL, REDIS_URL

# Apply the schema to your Postgres (must have pgvector available):
psql "$DATABASE_URL_PSQL" -f migrations/001_init.sql

# Ingest one company to start (free tier; takes a few minutes):
python -m scripts.ingest --tickers AAPL

# Boot the API:
uvicorn app.main:app --reload
# -> http://localhost:8000/healthz  should return {"ok": true}
```

> `DATABASE_URL` uses the `postgresql+asyncpg://` driver for the app. For the
> `psql` migration command use the plain `postgresql://` form of the same URL.

Quality gates:
```bash
ruff check .
mypy --strict app
pytest
```

### 2. Frontend

```bash
cd frontend
pnpm install
cp .env.local.example .env.local   # set API_BASE_URL=http://localhost:8000
pnpm dev
# -> http://localhost:3000
```

```bash
pnpm typecheck
pnpm lint
```

---

## Known limitations

- **Render free-tier cold starts.** The backend sleeps after ~15 min idle; the first request then takes 30–60s. Expected, not a bug.
- **Free-model rate limits.** OpenRouter free models are rate-limited and occasionally queue. Heavy use may hit 429s.
- **Streaming is token-relayed, not true LLM streaming.** The final answer is sliced and streamed for UX; the synthesis call itself is not yet streamed delta-by-delta. Documented as a future improvement in the code.
- **Verifier JSON flakiness.** The verifier sometimes returns malformed JSON; the verifier retries twice then records the citation as unverified (`verified = NULL`) rather than guessing.
- **Corpus scope.** Built around 11 large-cap companies and their recent filings. Questions outside the ingested set will (correctly) return "insufficient evidence."

---

## Repository layout

```
backend/
  app/
    llm/          provider abstractions (only place vendor LLM SDKs are imported)
    embeddings/   Gemini embedder (only place that SDK is imported)
    ingestion/    edgar fetch, chunker, embedder, pipeline
    retrieval/    vector, keyword (BM25), hybrid (RRF)
    agent/        tools, prompts, hand-rolled loop
    verification/ citation parser + verifier
    api/          FastAPI endpoints (SSE + REST)
    cache/        embedding / retrieval / LLM caches
    observability/ LangFuse wrapper
  eval/           runner, metrics, dataset.yaml
  scripts/        ingest CLI, agent smoke test
  migrations/     001_init.sql
  tests/
frontend/
  app/            App Router pages (home, query, eval) + proxy route
  components/      StreamingAnswer, CitationPanel, SourceViewer, ui/*
  lib/            typed API client, SSE parser, types
  hooks/          useQueryStream
docs/             architecture, eval methodology, cost analysis, journal, resume bullets
```

See [docs/architecture.md](docs/architecture.md) for the full design rationale.
