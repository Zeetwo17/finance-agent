# Project journal

Reverse-chronological log of meaningful changes and decisions.

---

## 2026-07-21 — Eval improvements & verifier model migration

Improved citation recall from 45% to 100% by strengthening the system prompt's
citation mandate. Added multi-company comparison search strategy. Migrated
verifier model to `nvidia/nemotron-3-ultra-550b-a55b:free` after Qwen and Llama
free tiers were discontinued by OpenRouter.

Also fixed a SQLAlchemy `greenlet_spawn` error in the ingestion pipeline by
isolating each filing's DB work in its own session, and hardened the eval runner
to isolate verification/judge failures from the DB session.

## 2026-07-20 — Multi-company ingestion & first eval run

Ingested 11 companies (AAPL, MSFT, NVDA, TSLA, AMZN, GOOGL, META, JPM, V, UNH,
XOM) totaling 6,033 chunks from SEC filings. Ran the first eval suite pass —
identified citation recall as the weakest metric and prioritized prompt
improvements.

## 2026-07-19 — Citation URL deduplication fix

Fixed duplicate citation URLs being generated in the verification pipeline.
Ensured each citation maps to a unique filing URL.

## 2026-06-13 — Initial implementation

Built the full codebase:

- Backend: config, async DB layer, ORM models, FastAPI app.
- Provider abstractions: `LLMClient`/`EmbeddingClient`, OpenRouter client,
  Gemini embedder, factory.
- Ingestion: edgartools fetch, section-aware chunker, batched/cached embedder,
  pipeline, ingest CLI.
- Retrieval: vector (pgvector cosine), keyword (Postgres FTS), hybrid (RRF).
- Agent: tool specs, system prompt, hand-rolled tool-calling loop (max 6 iters).
- Verification: citation parser + cheap-model verifier (retry-then-NULL).
- API: SSE `POST /api/query` + REST read endpoints.
- Caches: embeddings (30d), retrieval (5m), eval-mode LLM (1h).
- Observability: LangFuse wrapper, Sentry init.
- Eval: runner, metrics, 5 starter questions.
- Tests: factory, chunker, parser, RRF.
- Deploy: Dockerfile, render.yaml.
- Frontend: Next.js 14 App Router — home, query, eval pages; streaming
  components; SSE client.
- Docs: README, architecture, eval methodology, cost analysis.
