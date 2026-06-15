/**
 * Typed fetchers for the backend API. All calls go through the Next.js proxy
 * route at /api/proxy/... to avoid CORS. Server components must pass an
 * absolute `origin` (e.g. derived from request headers) since relative URLs
 * only work in the browser.
 */

import type {
  ApiResult,
  ChunkOut,
  CitationEventData,
  CompanyOut,
  DoneEventData,
  ErrorEventData,
  EvalRunOut,
  FilingOut,
  QueryOut,
  StatusEventData,
  TokenEventData,
} from '@/lib/types';

const PROXY_PREFIX = '/api/proxy';

function proxyUrl(path: string, origin?: string): string {
  return `${origin ?? ''}${PROXY_PREFIX}${path}`;
}

async function getJson<T>(path: string, origin?: string): Promise<ApiResult<T>> {
  let response: Response;
  try {
    response = await fetch(proxyUrl(path, origin), { cache: 'no-store' });
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : 'Network error';
    return { ok: false, status: 0, message };
  }
  if (!response.ok) {
    return {
      ok: false,
      status: response.status,
      message: `Request to ${path} failed with status ${response.status}`,
    };
  }
  try {
    return { ok: true, data: (await response.json()) as T };
  } catch {
    return { ok: false, status: response.status, message: `Invalid JSON from ${path}` };
  }
}

export function getCompanies(origin?: string): Promise<ApiResult<CompanyOut[]>> {
  return getJson<CompanyOut[]>('/api/companies', origin);
}

export function getFilings(ticker: string, origin?: string): Promise<ApiResult<FilingOut[]>> {
  return getJson<FilingOut[]>(`/api/filings?ticker=${encodeURIComponent(ticker)}`, origin);
}

export function getChunk(chunkId: string, origin?: string): Promise<ApiResult<ChunkOut>> {
  return getJson<ChunkOut>(`/api/chunks/${encodeURIComponent(chunkId)}`, origin);
}

export function getLatestEvalRun(origin?: string): Promise<ApiResult<EvalRunOut>> {
  return getJson<EvalRunOut>('/api/eval/latest', origin);
}

export function getQuery(queryId: string, origin?: string): Promise<ApiResult<QueryOut>> {
  return getJson<QueryOut>(`/api/queries/${encodeURIComponent(queryId)}`, origin);
}

// ---------------------------------------------------------------------------
// SSE streaming for POST /api/query
// ---------------------------------------------------------------------------

export interface StreamHandlers {
  onStatus?: (data: StatusEventData) => void;
  onToken?: (data: TokenEventData) => void;
  onCitation?: (data: CitationEventData) => void;
  onDone?: (data: DoneEventData) => void;
  onError?: (data: ErrorEventData) => void;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

function isAbortError(err: unknown): boolean {
  return err instanceof DOMException && err.name === 'AbortError';
}

function toNumber(value: unknown): number {
  if (typeof value === 'number' && Number.isFinite(value)) return value;
  if (typeof value === 'string') {
    const parsed = Number(value);
    if (Number.isFinite(parsed)) return parsed;
  }
  return 0;
}

function parseCitation(d: Record<string, unknown>): CitationEventData | null {
  if (
    typeof d.marker !== 'string' ||
    typeof d.chunk_id !== 'string' ||
    typeof d.claim_text !== 'string'
  ) {
    return null;
  }
  return {
    marker: d.marker,
    chunk_id: d.chunk_id,
    claim_text: d.claim_text,
    verified: typeof d.verified === 'boolean' ? d.verified : null,
    section: typeof d.section === 'string' ? d.section : null,
    ticker: typeof d.ticker === 'string' ? d.ticker : '',
    filing_type: typeof d.filing_type === 'string' ? d.filing_type : '',
    filing_date: typeof d.filing_date === 'string' ? d.filing_date : '',
    url: typeof d.url === 'string' ? d.url : null,
  };
}

function parseDone(d: Record<string, unknown>): DoneEventData | null {
  if (typeof d.query_id !== 'string') return null;
  return {
    query_id: d.query_id,
    latency_ms: toNumber(d.latency_ms),
    cost_usd: toNumber(d.cost_usd),
    projected_cost_usd: toNumber(d.projected_cost_usd),
    iterations: toNumber(d.iterations),
  };
}

/** Parse one SSE event block ("event: x\ndata: {...}") and dispatch it. */
function dispatchBlock(block: string, handlers: StreamHandlers): void {
  let eventName = 'message';
  const dataLines: string[] = [];
  for (const rawLine of block.split('\n')) {
    const line = rawLine.trimEnd();
    if (line.startsWith('event:')) {
      eventName = line.slice('event:'.length).trim();
    } else if (line.startsWith('data:')) {
      dataLines.push(line.slice('data:'.length).trimStart());
    }
  }
  if (dataLines.length === 0) return;

  let parsed: unknown;
  try {
    parsed = JSON.parse(dataLines.join('\n'));
  } catch {
    return; // Malformed data payload — skip rather than crash the stream.
  }
  if (!isRecord(parsed)) return;

  switch (eventName) {
    case 'status':
      if (typeof parsed.stage === 'string') handlers.onStatus?.({ stage: parsed.stage });
      break;
    case 'token':
      if (typeof parsed.text === 'string') handlers.onToken?.({ text: parsed.text });
      break;
    case 'citation': {
      const citation = parseCitation(parsed);
      if (citation !== null) handlers.onCitation?.(citation);
      break;
    }
    case 'done': {
      const done = parseDone(parsed);
      if (done !== null) handlers.onDone?.(done);
      break;
    }
    case 'error':
      handlers.onError?.({
        message: typeof parsed.message === 'string' ? parsed.message : 'Unknown stream error',
      });
      break;
    default:
      break; // Unknown event names are ignored (forward compatibility).
  }
}

/**
 * POST the question to /api/query (via the proxy) and consume the SSE
 * response, dispatching each event to its typed handler.
 *
 * This function never throws for expected failures: network errors and bad
 * statuses are routed to `onError`; an AbortSignal cancellation returns
 * silently.
 */
export async function streamQuery(
  question: string,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(proxyUrl('/api/query'), {
      method: 'POST',
      headers: {
        'content-type': 'application/json',
        accept: 'text/event-stream',
      },
      body: JSON.stringify({ question }),
      signal,
    });
  } catch (err: unknown) {
    if (isAbortError(err)) return;
    handlers.onError?.({ message: err instanceof Error ? err.message : 'Network error' });
    return;
  }

  if (!response.ok || response.body === null) {
    handlers.onError?.({ message: `Query request failed with status ${response.status}` });
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      // Strip CR so both \n\n and \r\n\r\n delimit event blocks.
      buffer += decoder.decode(value, { stream: true }).replace(/\r/g, '');
      let separatorIndex = buffer.indexOf('\n\n');
      while (separatorIndex !== -1) {
        const block = buffer.slice(0, separatorIndex);
        buffer = buffer.slice(separatorIndex + 2);
        if (block.trim().length > 0) dispatchBlock(block, handlers);
        separatorIndex = buffer.indexOf('\n\n');
      }
    }
    buffer += decoder.decode().replace(/\r/g, '');
    if (buffer.trim().length > 0) dispatchBlock(buffer, handlers);
  } catch (err: unknown) {
    if (isAbortError(err)) return;
    handlers.onError?.({ message: err instanceof Error ? err.message : 'Stream interrupted' });
  }
}
