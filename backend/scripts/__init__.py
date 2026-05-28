"""Operational CLI scripts (ingestion, agent smoke test).

Run as modules from the ``backend/`` directory, e.g.::

    python -m scripts.ingest --tickers AAPL,MSFT
    python -m scripts.test_agent

Unlike application code, scripts in this package may use ``print()``.
"""
