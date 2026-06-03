"""Eval runner: executes the dataset through the agent pipeline and persists scores.

Run from the ``backend/`` directory::

    python -m eval.runner --dataset eval/dataset.yaml --git-sha $(git rev-parse HEAD)

For each question the runner creates a ``queries`` row, runs the agent,
verifies citations, scores the answer with the metrics in
:mod:`eval.metrics`, and inserts an ``eval_results`` row. Aggregates land in
a single ``eval_runs`` row.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any

import yaml

from app.agent.loop import run_agent
from app.config import get_settings
from app.db import SessionLocal
from app.models import EvalResult, EvalRun, Query
from app.verification.verifier import verify_answer
from eval.metrics import citation_precision, citation_recall, factual_accuracy

log = logging.getLogger(__name__)

_REQUIRED_KEYS = ("id", "category", "question", "expected_answer")


@dataclass(slots=True)
class _QuestionOutcome:
    question_id: str
    category: str
    factual_score: float | None
    cit_precision: float | None
    cit_recall: float | None
    cost_usd: float
    latency_ms: int | None
    error: str | None = None


def _load_dataset(dataset_path: str) -> list[dict[str, Any]]:
    """Load and minimally validate the YAML dataset."""
    with open(dataset_path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, list) or not data:
        raise ValueError(f"Dataset {dataset_path!r} must be a non-empty YAML list of questions")
    items: list[dict[str, Any]] = []
    for i, raw in enumerate(data):
        if not isinstance(raw, dict):
            raise ValueError(f"Dataset entry {i} is not a mapping: {raw!r}")
        missing = [key for key in _REQUIRED_KEYS if key not in raw]
        if missing:
            raise ValueError(f"Dataset entry {i} missing keys {missing}: {raw!r}")
        items.append(dict(raw))
    return items


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


async def _run_question(
    run_id: uuid.UUID, item: dict[str, Any], git_sha: str
) -> _QuestionOutcome:
    """Run one dataset question end-to-end and persist its EvalResult row."""
    question_id = str(item["id"])
    category = str(item["category"])
    question = str(item["question"])
    expected = str(item["expected_answer"])

    started = time.monotonic()
    async with SessionLocal() as session:
        query = Query(question=question, status="running", git_sha=git_sha)
        session.add(query)
        await session.commit()

        result = await run_agent(session, question, query.id)

        # Verification and judge scoring use the "cheap" model which may be
        # unreliable on free tier. Isolate failures so they don't corrupt the
        # DB session — score as None/empty on failure rather than crashing.
        try:
            citations = await verify_answer(session, query.id, result.answer, result.chunk_map)
        except Exception as exc:
            log.warning("verify_answer_failed question=%s err=%s", question_id, exc)
            citations = []

        latency_ms = int((time.monotonic() - started) * 1000)

        try:
            factual_score, judge_reasoning = await factual_accuracy(
                question, expected, result.answer
            )
        except Exception as exc:
            log.warning("factual_accuracy_failed question=%s err=%s", question_id, exc)
            factual_score = None
            judge_reasoning = f"judge failed: {exc}"

        cit_prec = citation_precision(citations)
        cit_rec = citation_recall(result.answer, citations)

        query.answer = result.answer
        query.status = "complete"
        query.cost_usd = result.cost_usd
        query.projected_cost_usd = result.projected_cost_usd
        query.input_tokens = result.input_tokens
        query.output_tokens = result.output_tokens
        query.latency_ms = latency_ms
        query.iterations = result.iterations

        session.add(
            EvalResult(
                run_id=run_id,
                question_id=question_id,
                question=question,
                category=category,
                expected_answer=expected,
                actual_answer=result.answer,
                factual_score=factual_score,
                citation_precision=cit_prec,
                citation_recall=cit_rec,
                judge_reasoning=judge_reasoning,
                query_id=query.id,
            )
        )
        await session.commit()

    return _QuestionOutcome(
        question_id=question_id,
        category=category,
        factual_score=factual_score,
        cit_precision=cit_prec,
        cit_recall=cit_rec,
        cost_usd=result.cost_usd,
        latency_ms=latency_ms,
    )


async def _record_failure(run_id: uuid.UUID, item: dict[str, Any], error: str) -> None:
    """Persist a failed question as an EvalResult row with null scores."""
    async with SessionLocal() as session:
        session.add(
            EvalResult(
                run_id=run_id,
                question_id=str(item["id"]),
                question=str(item["question"]),
                category=str(item["category"]),
                expected_answer=str(item["expected_answer"]),
                actual_answer=None,
                factual_score=None,
                citation_precision=None,
                citation_recall=None,
                judge_reasoning=f"run failed: {error}",
                query_id=None,
            )
        )
        await session.commit()


def _fmt(value: float | None, width: int = 7) -> str:
    return f"{value:>{width}.3f}" if value is not None else f"{'—':>{width}}"


def _log_summary(
    outcomes: list[_QuestionOutcome],
    run_id: uuid.UUID,
    factual_mean: float | None,
    precision_mean: float | None,
    recall_mean: float | None,
    total_cost: float,
    avg_latency_ms: int | None,
) -> None:
    lines = [
        "",
        f"===== Eval run {run_id} =====",
        f"{'id':<10} {'category':<16} {'factual':>7} {'prec':>7} {'recall':>7} "
        f"{'cost$':>9} {'ms':>7}",
    ]
    for o in outcomes:
        latency = f"{o.latency_ms:>7d}" if o.latency_ms is not None else f"{'—':>7}"
        row = (
            f"{o.question_id:<10} {o.category:<16} {_fmt(o.factual_score)} "
            f"{_fmt(o.cit_precision)} {_fmt(o.cit_recall)} {o.cost_usd:>9.6f} {latency}"
        )
        if o.error:
            row += f"  ERROR: {o.error}"
        lines.append(row)
    avg_latency = f"{avg_latency_ms}ms" if avg_latency_ms is not None else "—"
    lines.append(
        f"AGGREGATE  factual={_fmt(factual_mean).strip()} "
        f"precision={_fmt(precision_mean).strip()} recall={_fmt(recall_mean).strip()} "
        f"total_cost=${total_cost:.6f} avg_latency={avg_latency}"
    )
    log.info("\n".join(lines))


async def run_eval(dataset_path: str, git_sha: str) -> None:
    """Run every dataset question through the agent pipeline and persist scores."""
    items = _load_dataset(dataset_path)

    async with SessionLocal() as session:
        run = EvalRun(git_sha=git_sha, dataset_path=dataset_path, total_questions=len(items))
        session.add(run)
        await session.commit()
        run_id = run.id

    log.info(
        "eval_run_started run_id=%s questions=%d git_sha=%s dataset=%s",
        run_id,
        len(items),
        git_sha,
        dataset_path,
    )

    outcomes: list[_QuestionOutcome] = []
    for item in items:
        question_id = str(item["id"])
        log.info("question_started id=%s category=%s", question_id, item["category"])
        try:
            outcome = await _run_question(run_id, item, git_sha)
        except Exception as exc:
            log.exception("question_failed id=%s", question_id)
            await _record_failure(run_id, item, str(exc))
            outcome = _QuestionOutcome(
                question_id=question_id,
                category=str(item["category"]),
                factual_score=None,
                cit_precision=None,
                cit_recall=None,
                cost_usd=0.0,
                latency_ms=None,
                error=str(exc),
            )
        outcomes.append(outcome)

    factual_mean = _mean([o.factual_score for o in outcomes if o.factual_score is not None])
    precision_mean = _mean([o.cit_precision for o in outcomes if o.cit_precision is not None])
    recall_mean = _mean([o.cit_recall for o in outcomes if o.cit_recall is not None])
    total_cost = sum(o.cost_usd for o in outcomes)
    latencies = [float(o.latency_ms) for o in outcomes if o.latency_ms is not None]
    latency_mean = _mean(latencies)
    avg_latency_ms = int(latency_mean) if latency_mean is not None else None

    async with SessionLocal() as session:
        run_row = await session.get(EvalRun, run_id)
        if run_row is None:
            raise RuntimeError(f"EvalRun {run_id} disappeared mid-run")
        run_row.factual_accuracy = factual_mean
        run_row.citation_precision = precision_mean
        run_row.citation_recall = recall_mean
        run_row.total_cost_usd = total_cost
        run_row.avg_latency_ms = avg_latency_ms
        await session.commit()

    _log_summary(
        outcomes, run_id, factual_mean, precision_mean, recall_mean, total_cost, avg_latency_ms
    )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the eval dataset through the agent pipeline and persist scores."
    )
    parser.add_argument(
        "--dataset",
        default="eval/dataset.yaml",
        help="Path to the YAML dataset (default: eval/dataset.yaml)",
    )
    parser.add_argument(
        "--git-sha",
        default=get_settings().git_sha,
        help="Git SHA to tag the run with (default: GIT_SHA env or 'local')",
    )
    return parser.parse_args()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    args = _parse_args()
    asyncio.run(run_eval(args.dataset, args.git_sha))
