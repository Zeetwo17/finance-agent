-- 001_init.sql
-- Initial schema for the Financial Research Agent.
-- Apply to a fresh Supabase Postgres database.

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- =========================================================================
-- companies: one row per US public company we ingest filings for.
-- =========================================================================
CREATE TABLE IF NOT EXISTS companies (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    ticker      TEXT UNIQUE NOT NULL,
    name        TEXT NOT NULL,
    cik         TEXT,
    sic         TEXT,
    industry    TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_companies_ticker ON companies (ticker);

-- =========================================================================
-- filings: one row per SEC filing (10-K, 10-Q, 8-K).
-- =========================================================================
CREATE TABLE IF NOT EXISTS filings (
    id                UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    company_id        UUID NOT NULL REFERENCES companies (id) ON DELETE CASCADE,
    filing_type       TEXT NOT NULL,
    filing_date       DATE NOT NULL,
    period_end        DATE,
    accession_number  TEXT UNIQUE NOT NULL,
    url               TEXT,
    raw_text_sha256   TEXT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_filings_company   ON filings (company_id);
CREATE INDEX IF NOT EXISTS ix_filings_type_date ON filings (filing_type, filing_date DESC);

-- =========================================================================
-- chunks: text chunks with 768-dim Gemini embeddings.
-- =========================================================================
CREATE TABLE IF NOT EXISTS chunks (
    id           UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    filing_id    UUID NOT NULL REFERENCES filings (id) ON DELETE CASCADE,
    section      TEXT,
    chunk_index  INTEGER NOT NULL,
    text         TEXT NOT NULL,
    token_count  INTEGER NOT NULL,
    embedding    vector(768),
    text_tsv     TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_chunks_filing  ON chunks (filing_id);
CREATE INDEX IF NOT EXISTS ix_chunks_section ON chunks (section);

-- HNSW index for ANN search (cosine).
CREATE INDEX IF NOT EXISTS ix_chunks_embedding_hnsw
    ON chunks
    USING hnsw (embedding vector_cosine_ops);

-- GIN index for BM25-style full text retrieval.
CREATE INDEX IF NOT EXISTS ix_chunks_text_tsv
    ON chunks
    USING GIN (text_tsv);

-- =========================================================================
-- queries: one row per question submitted to the agent.
-- =========================================================================
CREATE TABLE IF NOT EXISTS queries (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    question            TEXT NOT NULL,
    answer              TEXT,
    agent_trace         JSONB,
    cost_usd            NUMERIC(10, 6) NOT NULL DEFAULT 0,
    projected_cost_usd  NUMERIC(10, 6) NOT NULL DEFAULT 0,
    input_tokens        INTEGER NOT NULL DEFAULT 0,
    output_tokens       INTEGER NOT NULL DEFAULT 0,
    latency_ms          INTEGER,
    iterations          INTEGER,
    status              TEXT NOT NULL DEFAULT 'pending',
    git_sha             TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_queries_created ON queries (created_at DESC);
CREATE INDEX IF NOT EXISTS ix_queries_status  ON queries (status);

-- =========================================================================
-- citations: extracted citation markers with verification status.
-- =========================================================================
CREATE TABLE IF NOT EXISTS citations (
    id                     UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    query_id               UUID NOT NULL REFERENCES queries (id) ON DELETE CASCADE,
    chunk_id               UUID NOT NULL REFERENCES chunks (id) ON DELETE CASCADE,
    claim_text             TEXT NOT NULL,
    marker                 TEXT NOT NULL,
    verified               BOOLEAN,
    verification_reasoning TEXT,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_citations_query ON citations (query_id);
CREATE INDEX IF NOT EXISTS ix_citations_chunk ON citations (chunk_id);

-- =========================================================================
-- eval_runs: one row per eval batch.
-- =========================================================================
CREATE TABLE IF NOT EXISTS eval_runs (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    git_sha             TEXT NOT NULL,
    dataset_path        TEXT NOT NULL,
    total_questions     INTEGER NOT NULL,
    factual_accuracy    NUMERIC(5, 4),
    citation_precision  NUMERIC(5, 4),
    citation_recall     NUMERIC(5, 4),
    total_cost_usd      NUMERIC(10, 6) NOT NULL DEFAULT 0,
    avg_latency_ms      INTEGER,
    notes               TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- =========================================================================
-- eval_results: per-question results for an eval run.
-- =========================================================================
CREATE TABLE IF NOT EXISTS eval_results (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    run_id              UUID NOT NULL REFERENCES eval_runs (id) ON DELETE CASCADE,
    question_id         TEXT NOT NULL,
    question            TEXT NOT NULL,
    category            TEXT,
    expected_answer     TEXT,
    actual_answer       TEXT,
    factual_score       NUMERIC(3, 2),
    citation_precision  NUMERIC(5, 4),
    citation_recall     NUMERIC(5, 4),
    judge_reasoning     TEXT,
    query_id            UUID REFERENCES queries (id) ON DELETE SET NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_eval_results_run ON eval_results (run_id);
