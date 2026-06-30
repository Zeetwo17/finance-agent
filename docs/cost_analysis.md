# Cost analysis

The project is built to run at **$0 measured cost** on free tiers. To make that
claim honest rather than hand-wavy, every query also records a **projected**
cost: what the same token usage would cost at representative paid rates. Both
`cost_usd` (actual, ~0) and `projected_cost_usd` are written to the `queries`
table per request.

## Where the numbers come from

- **Actual cost** = `LLMClient.cost(usage)`, which returns `0.0` for the free
  OpenRouter models. Embeddings are free on Gemini's tier. So measured per-query
  cost is `$0.00`.
- **Projected cost** = `LLMClient.projected_cost(usage)` in
  `backend/app/llm/base.py`, currently modeled on Llama 3.3 70B paid pricing:

  | Direction | Rate |
  | --- | --- |
  | Input tokens | $0.59 / 1M |
  | Output tokens | $0.79 / 1M |

  `projected_cost = input_tokens/1e6 * 0.59 + output_tokens/1e6 * 0.79`

These rates are an approximation for accounting, not a quote. Update them in one
place (`base.py`) if you re-baseline against a different model.

## Per-query cost model

A typical query makes several synthesis calls (one per agent iteration, up to 6)
plus one verifier call per cited claim. Token usage dominates the projection;
embeddings are negligible and usually cache-served.

> **Fill these in from real data after a run.** Query
> `SELECT avg(input_tokens), avg(output_tokens), avg(projected_cost_usd),
> avg(latency_ms) FROM queries WHERE status='done';`

| Quantity | Value |
| --- | --- |
| Avg input tokens / query | _[MEASURE]_ |
| Avg output tokens / query | _[MEASURE]_ |
| Actual cost / query | $0.00 (free tier) |
| Projected cost / query | _[MEASURE]_ |

## Embedding cost

- Model: Gemini `text-embedding-004`, 768-dim, free tier (≈1,500 RPM).
- Ingestion batches 100 chunks/request and caches by `sha256(text)` for 30 days,
  so re-ingestion and overlapping corpora cost nothing.
- A full 10-company corpus is a few thousand chunks → a few dozen batched
  requests, well inside the free quota. Actual embedding cost: **$0.00**.

## Scaling projections (paid-tier hypothetical)

If the project were moved off free tiers and run at paid rates, projected LLM
cost scales linearly with query volume (let `c` = projected cost per query from
the table above):

| Queries / month | Projected LLM cost / month |
| --- | --- |
| 1,000 | `1,000 × c` |
| 10,000 | `10,000 × c` |
| 100,000 | `100,000 × c` |

Plus roughly fixed infrastructure if upgraded off free plans (managed Postgres,
Redis, backend host) — independent of query volume until the corpus or
concurrency forces a larger instance.

## Cost-control levers

1. **Caching.** The embedding cache (30-day) and retrieval cache (5-min) cut
   repeated work to zero; the eval-mode LLM cache makes eval re-runs free and
   deterministic. These are the biggest single levers.
2. **Cheap verifier.** Citation verification — the highest-volume LLM operation
   (one call per claim) — runs on the 7B model, not the 70B synthesis model.
3. **Iteration cap.** The agent loop is hard-capped at 6 iterations, bounding
   worst-case synthesis token spend per query.
4. **Lean tool results.** Tool results return 300-char excerpts, not full
   chunks, keeping the synthesis context (and input-token cost) small.
5. **Smaller / fewer retrieved chunks.** Lowering `k` trims input tokens at a
   recall trade-off; tune against the eval set.

All projected figures above are placeholders until a real eval/query run
populates the `queries` table. Do not cite them externally until then.
