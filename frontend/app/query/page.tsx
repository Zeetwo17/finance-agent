'use client';

import {
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
  type JSX,
} from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { AlertTriangle, ExternalLink, Loader2 } from 'lucide-react';

import { CitationPanel } from '@/components/CitationPanel';
import { SearchBox } from '@/components/SearchBox';
import { SourceViewer } from '@/components/SourceViewer';
import { StreamingAnswer } from '@/components/StreamingAnswer';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { useQueryStream } from '@/hooks/useQueryStream';
import { markerKey } from '@/lib/utils';
import type { CitationEventData } from '@/lib/types';

const SHOW_DEBUG = process.env.NEXT_PUBLIC_SHOW_DEBUG === 'true';
const LANGFUSE_URL = 'https://cloud.langfuse.com';

export default function QueryPage(): JSX.Element {
  return (
    <Suspense
      fallback={
        <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading...
        </div>
      }
    >
      <QueryView />
    </Suspense>
  );
}

function Stat({ label, value }: { label: string; value: string }): JSX.Element {
  return (
    <div className="flex items-baseline gap-1.5">
      <span className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
        {label}
      </span>
      <span className="font-mono text-sm font-semibold">{value}</span>
    </div>
  );
}

function QueryView(): JSX.Element {
  const searchParams = useSearchParams();
  const question = searchParams.get('q') ?? '';

  const { state, start, stop } = useQueryStream();
  const [highlightedKey, setHighlightedKey] = useState<string | null>(null);
  const [sourceCitation, setSourceCitation] = useState<CitationEventData | null>(null);
  const highlightTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (question.trim().length === 0) return;
    start(question);
    return stop;
  }, [question, start, stop]);

  useEffect(
    () => () => {
      if (highlightTimer.current !== null) clearTimeout(highlightTimer.current);
    },
    [],
  );

  const jumpToCitation = useCallback((marker: string): void => {
    const key = markerKey(marker);
    const element = document.getElementById(`citation-${key}`);
    if (element !== null) {
      element.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
    setHighlightedKey(key);
    if (highlightTimer.current !== null) clearTimeout(highlightTimer.current);
    highlightTimer.current = setTimeout(() => setHighlightedKey(null), 1800);
  }, []);

  const openSource = useCallback((citation: CitationEventData): void => {
    setSourceCitation(citation);
  }, []);

  if (question.trim().length === 0) {
    return (
      <div className="mx-auto flex max-w-xl flex-col gap-6 py-12 text-center">
        <h1 className="text-2xl font-semibold tracking-tight">Ask a question</h1>
        <p className="text-sm text-muted-foreground">
          No question was provided. Enter one below or pick an example from the{' '}
          <Link href="/" className="font-medium text-primary underline-offset-4 hover:underline">
            home page
          </Link>
          .
        </p>
        <SearchBox />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3">
        <SearchBox key={question} initialValue={question} />
        <div className="flex items-center gap-3">
          <h1 className="truncate text-lg font-semibold tracking-tight" title={question}>
            {question}
          </h1>
          {state.isStreaming ? (
            <Badge variant="secondary" className="shrink-0">
              <Loader2 className="h-3 w-3 animate-spin" />
              {state.status ?? 'working'}
            </Badge>
          ) : null}
        </div>
      </div>

      {state.error !== null ? (
        <div className="flex items-start gap-3 rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            <p className="font-medium">Query failed</p>
            <p>{state.error}</p>
          </div>
        </div>
      ) : null}

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="flex flex-col gap-4">
          <Card className="overflow-hidden border-0 shadow-md ring-1 ring-border/50">
            <div className="h-1 bg-gradient-to-r from-primary/60 via-primary/30 to-transparent" />
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2 text-base">
                <svg
                  className="h-4 w-4 text-primary"
                  fill="none"
                  viewBox="0 0 24 24"
                  strokeWidth={1.5}
                  stroke="currentColor"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09zM18.259 8.715L18 9.75l-.259-1.035a3.375 3.375 0 00-2.455-2.456L14.25 6l1.036-.259a3.375 3.375 0 002.455-2.456L18 2.25l.259 1.035a3.375 3.375 0 002.455 2.456L21.75 6l-1.036.259a3.375 3.375 0 00-2.455 2.456z"
                  />
                </svg>
                Answer
              </CardTitle>
            </CardHeader>
            <CardContent className="px-6 pb-6">
              <StreamingAnswer
                text={state.answerText}
                citations={state.citations}
                isStreaming={state.isStreaming}
                onJumpToCitation={jumpToCitation}
                onOpenSource={openSource}
              />
            </CardContent>
          </Card>

          {state.done !== null ? (
            <div className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-xl border border-border/50 bg-gradient-to-r from-muted/60 to-muted/30 px-5 py-3.5 shadow-sm">
              <Stat label="Latency" value={`${(state.done.latency_ms / 1000).toFixed(1)}s`} />
              <span className="hidden h-4 w-px bg-border/60 sm:block" />
              <Stat label="Cost" value={`$${state.done.cost_usd.toFixed(4)}`} />
              <span className="hidden h-4 w-px bg-border/60 sm:block" />
              <Stat
                label="Projected cost"
                value={`$${state.done.projected_cost_usd.toFixed(4)}`}
              />
              <span className="hidden h-4 w-px bg-border/60 sm:block" />
              <Stat label="Iterations" value={String(state.done.iterations)} />
              {SHOW_DEBUG ? (
                <a
                  href={LANGFUSE_URL}
                  target="_blank"
                  rel="noreferrer"
                  className="ml-auto inline-flex items-center gap-1 text-xs font-medium text-primary underline-offset-4 hover:underline"
                  title={`Query ID: ${state.done.query_id}`}
                >
                  Debug trace (LangFuse)
                  <ExternalLink className="h-3 w-3" />
                </a>
              ) : null}
            </div>
          ) : null}
        </div>

        <aside className="flex flex-col gap-3">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">
            Citations ({state.citations.length})
          </h2>
          <CitationPanel
            citations={state.citations}
            highlightedKey={highlightedKey}
            onOpenSource={openSource}
          />
        </aside>
      </div>

      <SourceViewer citation={sourceCitation} onClose={() => setSourceCitation(null)} />
    </div>
  );
}
