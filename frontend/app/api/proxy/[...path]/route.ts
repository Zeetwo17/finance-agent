import { type NextRequest } from 'next/server';

/**
 * Generic forwarder to the FastAPI backend. Browser code calls
 * /api/proxy/<backend path> and this route relays the request to
 * API_BASE_URL, streaming the upstream response body straight through —
 * required for SSE passthrough on POST /api/query.
 */

export const dynamic = 'force-dynamic';

interface RouteContext {
  params: { path: string[] };
}

function backendBase(): string {
  return (process.env.API_BASE_URL ?? 'http://localhost:8000').replace(/\/+$/, '');
}

async function forward(request: NextRequest, pathSegments: string[]): Promise<Response> {
  const target = `${backendBase()}/${pathSegments.join('/')}${request.nextUrl.search}`;

  const headers = new Headers();
  const contentType = request.headers.get('content-type');
  if (contentType !== null) headers.set('content-type', contentType);
  const accept = request.headers.get('accept');
  if (accept !== null) headers.set('accept', accept);

  // Request bodies here are small JSON payloads — buffering them is fine.
  // The upstream RESPONSE body is never buffered: it is streamed through.
  const hasBody = request.method !== 'GET' && request.method !== 'HEAD';
  const body = hasBody ? await request.arrayBuffer() : undefined;

  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method: request.method,
      headers,
      body,
      cache: 'no-store',
    });
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : 'Upstream request failed';
    return Response.json({ message: `Backend unreachable: ${message}` }, { status: 502 });
  }

  const responseHeaders = new Headers();
  const upstreamContentType = upstream.headers.get('content-type');
  if (upstreamContentType !== null) responseHeaders.set('content-type', upstreamContentType);
  if (upstreamContentType !== null && upstreamContentType.includes('text/event-stream')) {
    responseHeaders.set('cache-control', 'no-cache, no-transform');
    responseHeaders.set('x-accel-buffering', 'no');
  }

  // Return the upstream body (a ReadableStream) directly — do NOT buffer.
  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: responseHeaders,
  });
}

export async function GET(request: NextRequest, context: RouteContext): Promise<Response> {
  return forward(request, context.params.path);
}

export async function POST(request: NextRequest, context: RouteContext): Promise<Response> {
  return forward(request, context.params.path);
}
