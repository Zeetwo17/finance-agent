# Architecture

This document describes how the Financial Research Agent is put together, why
the major pieces were chosen, and which alternatives were rejected and why.

## Two data flows

The system has a clean split between an **offline ingestion path** and an
**online query path**. They share only the database.

### Ingestion (offline, batch)

```
ticker → edgartools fetch → section-aware chunk → embed (batched, cached) → Postgres
```

1. **Fetch.** `app/ingestion/edgar.py` uses `edgartools` to pull the most
   recent 10-K, 10-Qs, and 8-Ks for a ticker, extracting plain text. edgartools
   is synchronous, so it is called inside `asyncio.to_thread` from the pipeline
   to avoid blocking the event loop.
2. **Chunk.** `app/ingestion/chunker.py` first splits a filing on `Item N` /
   `Part N` boundaries via regex, then recursively character-splits each section
   to a ~800-token budget with 100-token overlap (`tiktoken` for counting).
   Every chunk is prefixed with its section header (`[10-K — Item 1A. Risk
   Factors]`) so the section context travels with the text into the embedding
   and into the model's view.
3. **Embed.** `app/ingestion/embedder.py` batches 100 chunks per Gemini request
   with a small inter-request sleep, retries with backoff, and goes through the
   embedding cache (sha256 of text → vector) so re-ingestion is cheap.
4. **Store.** `app/ingestion/pipeline.py` upserts the `companies` row, skips any
   filing whose `accession_number` is already present (idempotent re-runs), and
   bulk-inserts `chunks` rows with their 768-dim embeddings.

### Query (online, per request)

```
question → agent loop → {search/get tools → hybrid retrieval} → synthesis → verify → stream
```

1. **Agent loop.** `app/agent/loop.py` runs a hand-rolled tool-calling loop
   (max 6 iterations). It calls the synthesis model with a tool spec; if the
   model returns tool calls, they are executed and their results fed back; when
   the model returns plain content, that is the final answer. Tokens and cost
   are accumulated per call. A final-answer fallback fires if iterations run out.
2. **Tools.** `app/agent/tools.py` exposes `search_filings` (hybrid search),
   `get_filing` (list what's ingested), and `get_section` (pull a named section
   from the latest filing of a type). Each retrieved chunk is registered in
   per-query `AgentState`, which assigns the small integer label the model cites
   as `[chunk:N]`. Tool results returned to the model are deliberately minimal:
   `{chunk_id, section, ticker, filing_type, filing_date, excerpt}` with a
   300-char excerpt — enough to reason over, small enough to keep context lean.
3. **Retrieval.** `app/retrieval/hybrid.py` runs vector search (pgvector cosine
   via the `<=>` operator over an HNSW index) and BM25-style search (Postgres
   `to_tsvector`/`ts_rank_cd` over a GIN index) in parallel, then fuses the two
   ranked lists with Reciprocal Rank Fusion (`score = Σ 1/(60 + rank)`),
   deduplicates by chunk id, and returns the top k.
4. **Verification.** After synthesis, `app/verification/parser.py` extracts each
   `[chunk:N]` marker and its containing sentence, and `verifier.py` asks the
   cheap model whether the cited chunk supports that sentence. Results are
   persisted as `citations` rows with `verified ∈ {true, false, NULL}`.
5. **Streaming.** `app/api/queries.py` exposes `POST /api/query` as Server-Sent
   Events: `status` (agent progress), `token` (answer text), `citation` (one per
   verified claim, enriched with filing metadata), and `done` (latency, cost,
   iteration count). Errors become an `error` event and flip the query row to
   `failed`.

## The provider abstraction

The single most important architectural rule: **vendor SDKs are imported only
inside `app/llm/` and `app/embeddings/`.** Everything else consumes providers
through `LLMClient` / `EmbeddingClient` obtained from
`app.llm.factory.get_llm(role)` / `get_embedder()`.

`LLMClient` is a small interface: `complete()`, `stream()`, plus `cost()` and
`projected_cost()` helpers. `get_llm("synthesis")` returns the large model;
`get_llm("cheap")` returns the verifier. Swapping a provider means adding one
file and one factory branch — no consumer changes, no agent-loop rewrite. This
is the whole reason the project does **not** use an agent framework.

## Caching

Three independent caches, all degrade gracefully to passthrough if Redis is
down:

- **Embeddings** (`cache/embeddings.py`): `embed:{sha256(text)}` → vector, 30-day TTL. Makes re-ingestion and repeated queries free.
- **Retrieval** (`cache/retrieval.py`): `search:{hash(query+filters)}` → results, 5-min TTL. Smooths bursty repeat queries.
- **LLM** (`cache/llm.py`): `llm:{model}:{sha256(request)}` → response, 1-hour TTL, **only active when `EVAL_MODE=true`**. This keeps production responses fresh while making eval re-runs deterministic and free.

## Design choices and rejected alternatives

**LangChain / LlamaIndex — rejected.** The agent loop is ~150 lines of explicit
control flow on `LLMClient`. A framework would add opaque abstractions over the
exact thing this project is meant to demonstrate (how a tool-calling RAG agent
actually works), make provider swaps harder, and bury the cost/token accounting
that the eval and cost-analysis docs depend on. The cost of hand-rolling is a
little boilerplate; the benefit is total visibility and a trivial provider
story.

**Pinecone / dedicated vector DB — rejected.** pgvector keeps vectors,
full-text, and relational data (companies, filings, queries, citations) in one
Supabase Postgres instance. That means one datastore to run on the free tier,
one place to join chunk → filing → company for citation enrichment, and hybrid
retrieval without cross-system fan-out. A dedicated vector DB would add a second
service and a second consistency boundary for no benefit at this scale.

**OpenAI embeddings — rejected.** Gemini `text-embedding-004` is free at this
volume and 768-dim (compact HNSW index, cheap storage). OpenAI embeddings would
introduce a paid dependency and a second vendor account against the project's
free-tier goal. The `EmbeddingClient` abstraction means switching later is one
file if requirements change.

**WebSockets for streaming — rejected.** The query response is strictly
server→client and one-shot. SSE over plain HTTP is simpler, proxies cleanly
through the Next.js route, needs no special server handling, and reconnects with
standard semantics. WebSockets would add bidirectional machinery the UI never
uses.

**True LLM token streaming — deferred, not rejected.** The synthesis call
currently completes fully before its answer is sliced and relayed as `token`
events. Forwarding provider deltas as they arrive is a planned improvement; the
SSE protocol and frontend parser already accommodate it (they treat tokens as an
opaque stream), so it is a backend-only change when prioritized.
