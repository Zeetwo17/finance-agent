# Eval methodology

The eval harness measures whether the agent's answers are **factually correct**
and whether its **citations are trustworthy**. It lives in `backend/eval/` and
writes results to the `eval_runs` and `eval_results` tables so quality can be
tracked across git revisions.

## Dataset design

The dataset (`backend/eval/dataset.yaml`) is a list of questions, each with an
`id`, a `category`, the `question` text, and an `expected_answer` (ground
truth). The target is **50 questions, ~10 per category**:

| Category | What it probes |
| --- | --- |
| `numeric_lookup` | A single figure from a filing (e.g. total net sales). |
| `list_extraction` | A set of items (e.g. named risk factors, segments). |
| `comparison` | A relation between two companies or two periods. |
| `trend` | A direction of change over time (e.g. revenue growth). |
| `risk` | Qualitative risk-factor synthesis. |

**This repo ships 5 starter questions**, one per category, over AAPL / MSFT /
NVIDIA 10-Ks. The remaining 45 are curated by the user. Every shipped
expected-answer is deliberately marked `VERIFY AGAINST FILING:` — these are
**placeholders to be validated against the actual filing before any eval number
is trusted.** Ground truth is a human responsibility; the model may draft
candidate questions but does not get to grade itself against unverified answers.

## Metrics

All three are defined in `backend/eval/metrics.py`. The definitions below match
the code exactly.

### Factual accuracy (LLM-as-judge)
`factual_accuracy(question, expected, actual) -> (score, reasoning)`

The cheap model (`get_llm("cheap")`) compares the actual answer to the expected
answer and returns a score in `[0.0, 1.0]`: `1.0` for fully consistent, `0.0`
for contradictory or missing, partial credit between. The judge is told to
ignore style, length, and citation markers and judge factual consistency only.
Output is parsed as strict JSON with fenced-block and brace-extraction
fallbacks; after two failed retries the score falls back to
`(0.0, "judge unparseable")` rather than raising.

### Citation precision
`citation_precision(citations) -> float | None`

Of the citations that received a verdict (`verified is not None`), the fraction
that verified `True`. Returns `None` (not `0.0`) when there are no citations or
none reached a verdict — precision is genuinely undefined there, and conflating
that with zero would punish answers unfairly.

### Citation recall
`citation_recall(answer, citations) -> float | None`

Of the *factual* sentences in the answer — sentences that still contain a digit
or `%` after `[chunk:N]` markers are stripped — the fraction that carry at least
one citation marker. The marker-stripping matters: it prevents the digits inside
`[chunk:3]` from making an otherwise non-factual sentence count as factual.
Returns `None` when the answer has no factual sentences.

## Scoring rubric in practice

- A **good** answer scores high factual accuracy, high citation precision (its
  citations actually support its claims), and high citation recall (it cites its
  factual claims rather than asserting them bare).
- An answer that is correct but **under-cites** shows high accuracy, high
  precision, low recall.
- An answer that **over-claims** — cites chunks that don't support the sentence —
  shows lower precision even if accuracy looks fine.

## LLM-as-judge caveats

- The judge is the same small free-tier model used for verification; it is
  cheap, not authoritative. Treat scores as a **relative** signal across
  revisions, not an absolute grade.
- Judge variance is real. For comparisons across commits, run with
  `EVAL_MODE=true` so the LLM cache makes identical (question, prompt) pairs
  deterministic and the comparison isolates code changes.
- Accuracy depends entirely on the human-curated `expected_answer`. Garbage
  ground truth produces confident, meaningless scores.

## Known failure modes

- **Verifier JSON flakiness.** The 7B verifier sometimes emits malformed JSON.
  The verifier retries twice with a "JSON only" reminder, then records the
  citation as `verified = NULL` (unverified) rather than guessing a verdict.
  These NULLs are excluded from precision's denominator.
- **Free-model tool-call hallucination.** Smaller models occasionally write a
  fake tool result as plain text instead of issuing a real tool call. The agent
  loop flags a suspected hallucination on iteration 1 (heuristic on JSON-ish
  content) into the trace; it does not silently accept fabricated evidence.
- **Sentence segmentation edge cases.** The factual-sentence regex is heuristic;
  unusual formatting (tables flattened to text, bulleted fragments) can
  mis-segment and skew recall slightly.

## What to improve next

1. Expand to the full 50-question, human-validated dataset.
2. Add a stronger judge tier (optional paid model) as an occasional cross-check
   against the cheap judge to quantify judge bias.
3. Score retrieval directly (was the supporting chunk even retrieved?) to
   separate retrieval failures from synthesis failures.
4. Track per-category breakdowns over time, not just the aggregate, to catch
   regressions localized to one question type.
