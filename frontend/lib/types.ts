/**
 * Shared types mirroring the backend API contracts.
 *
 * SSE events come from POST /api/query (proxied through /api/proxy/api/query).
 * REST shapes mirror the FastAPI response models.
 */

// ---------------------------------------------------------------------------
// SSE event payloads
// ---------------------------------------------------------------------------

export interface StatusEventData {
  stage: string;
}

export interface TokenEventData {
  text: string;
}

export interface CitationEventData {
  marker: string;
  chunk_id: string;
  claim_text: string;
  verified: boolean | null;
  section: string | null;
  ticker: string;
  filing_type: string;
  filing_date: string;
  url: string | null;
}

export interface DoneEventData {
  query_id: string;
  latency_ms: number;
  cost_usd: number;
  projected_cost_usd: number;
  iterations: number;
}

export interface ErrorEventData {
  message: string;
}

/** Discriminated union of every event the query stream can emit. */
export type QueryStreamEvent =
  | { event: 'status'; data: StatusEventData }
  | { event: 'token'; data: TokenEventData }
  | { event: 'citation'; data: CitationEventData }
  | { event: 'done'; data: DoneEventData }
  | { event: 'error'; data: ErrorEventData };

// ---------------------------------------------------------------------------
// REST response shapes
// ---------------------------------------------------------------------------

export interface CompanyOut {
  id: string;
  ticker: string;
  name: string;
  industry: string | null;
  filing_count: number;
}

export interface FilingOut {
  id: string;
  filing_type: string;
  filing_date: string;
  period_end: string | null;
  accession_number: string;
  url: string | null;
}

export interface ChunkOut {
  id: string;
  section: string | null;
  chunk_index: number;
  text: string;
  token_count: number;
  ticker: string;
  filing: FilingOut;
}

export interface EvalRunOut {
  id: string;
  git_sha: string;
  total_questions: number;
  factual_accuracy: number | null;
  citation_precision: number | null;
  citation_recall: number | null;
  total_cost_usd: number;
  avg_latency_ms: number | null;
  created_at: string;
}

export interface QueryCitationOut {
  id: string;
  chunk_id: string;
  marker: string;
  claim_text: string;
  verified: boolean | null;
  verification_reasoning: string | null;
}

export interface QueryOut {
  id: string;
  question: string;
  answer: string | null;
  cost_usd: number;
  projected_cost_usd: number;
  input_tokens: number;
  output_tokens: number;
  latency_ms: number | null;
  iterations: number | null;
  status: string;
  git_sha: string | null;
  created_at: string;
  citations: QueryCitationOut[];
}

// ---------------------------------------------------------------------------
// Result type for fetchers (prefer results over exceptions for expected
// failures: backend down, 404, non-JSON body).
// ---------------------------------------------------------------------------

export type ApiResult<T> =
  | { ok: true; data: T }
  | { ok: false; status: number; message: string };
