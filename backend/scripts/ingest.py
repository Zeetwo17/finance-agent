"""CLI: ingest SEC filings for one or more tickers.

Usage (from the ``backend/`` directory)::

    python -m scripts.ingest --tickers AAPL,MSFT,NVDA

Fetches recent filings from EDGAR, chunks, embeds, and writes to the
database via :func:`app.ingestion.pipeline.ingest_company`. Prints per-ticker
``IngestStats`` and grand totals. Exit code 1 if any ticker fails.
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import sys
import time
from typing import Any

from app.ingestion.pipeline import ingest_company


def _numeric_fields(stats: Any) -> dict[str, float]:
    """Extract numeric counters from an IngestStats-like object for totals."""
    if dataclasses.is_dataclass(stats) and not isinstance(stats, type):
        raw: dict[str, Any] = dataclasses.asdict(stats)
    elif hasattr(stats, "__dict__"):
        raw = dict(vars(stats))
    else:
        raw = {}
    return {
        key: float(value)
        for key, value in raw.items()
        if isinstance(value, int | float) and not isinstance(value, bool)
    }


def _fmt_number(value: float) -> str:
    return str(int(value)) if value == int(value) else f"{value:.4f}"


async def _main_async(tickers: list[str]) -> int:
    totals: dict[str, float] = {}
    failed: list[str] = []

    started = time.monotonic()
    for ticker in tickers:
        print(f"--- Ingesting {ticker} ---")
        try:
            stats = await ingest_company(ticker)
        except Exception as exc:
            print(f"[{ticker}] FAILED: {exc}")
            failed.append(ticker)
            continue
        print(f"[{ticker}] {stats}")
        for key, value in _numeric_fields(stats).items():
            totals[key] = totals.get(key, 0.0) + value

    elapsed = time.monotonic() - started
    print(f"--- Totals ({len(tickers) - len(failed)}/{len(tickers)} tickers, {elapsed:.1f}s) ---")
    for key, value in sorted(totals.items()):
        print(f"  {key}: {_fmt_number(value)}")
    if failed:
        print(f"FAILED tickers: {', '.join(failed)}")
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ingest SEC filings (fetch, chunk, embed, store) for the given tickers."
    )
    parser.add_argument(
        "--tickers",
        required=True,
        help="Comma-separated ticker symbols, e.g. AAPL,MSFT,NVDA",
    )
    args = parser.parse_args()
    tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()]
    if not tickers:
        parser.error("--tickers must contain at least one ticker symbol")
    return asyncio.run(_main_async(tickers))


if __name__ == "__main__":
    sys.exit(main())
