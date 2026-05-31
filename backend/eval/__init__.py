"""Evaluation harness for the Financial Research Agent.

Contains the curated question dataset (``dataset.yaml``), scoring metrics
(``metrics.py``), and the runner (``runner.py``) that executes every question
through the full agent + verification pipeline and persists results to the
``eval_runs`` / ``eval_results`` tables.
"""
