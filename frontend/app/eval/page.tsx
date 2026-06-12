import type { JSX } from 'react';
import { headers } from 'next/headers';
import { BarChart3 } from 'lucide-react';

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { getLatestEvalRun } from '@/lib/api';
import type { EvalRunOut } from '@/lib/types';

export const dynamic = 'force-dynamic';

/**
 * Absolute origin of this Next.js server, derived from the incoming request,
 * so the server component can fetch through its own /api/proxy route.
 */
function requestOrigin(): string {
  const headerList = headers();
  const host = headerList.get('host') ?? 'localhost:3000';
  const proto = headerList.get('x-forwarded-proto') ?? 'http';
  return `${proto}://${host}`;
}

function formatRatio(value: number | null): string {
  if (value === null) return '—';
  return `${(Number(value) * 100).toFixed(1)}%`;
}

function formatCost(value: number): string {
  return `$${Number(value).toFixed(4)}`;
}

function formatLatency(value: number | null): string {
  if (value === null) return '—';
  return `${(Number(value) / 1000).toFixed(1)}s`;
}

function formatDate(value: string): string {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

function MetricCard({ label, value, hint }: { label: string; value: string; hint?: string }): JSX.Element {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">{label}</CardTitle>
      </CardHeader>
      <CardContent>
        <p className="text-3xl font-bold tracking-tight">{value}</p>
        {hint !== undefined ? <p className="mt-1 text-xs text-muted-foreground">{hint}</p> : null}
      </CardContent>
    </Card>
  );
}

function NoRunNotice({ message }: { message: string }): JSX.Element {
  return (
    <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed py-16 text-center">
      <BarChart3 className="h-8 w-8 text-muted-foreground" />
      <p className="text-sm font-medium">No eval run available</p>
      <p className="max-w-md text-sm text-muted-foreground">{message}</p>
    </div>
  );
}

function RunDetails({ run }: { run: EvalRunOut }): JSX.Element {
  return (
    <div className="flex flex-col gap-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <MetricCard
          label="Factual accuracy"
          value={formatRatio(run.factual_accuracy)}
          hint="LLM-judge score against curated ground truth"
        />
        <MetricCard
          label="Citation precision"
          value={formatRatio(run.citation_precision)}
          hint="Share of emitted citations that support their claim"
        />
        <MetricCard
          label="Citation recall"
          value={formatRatio(run.citation_recall)}
          hint="Share of expected citations the agent produced"
        />
        <MetricCard
          label="Questions"
          value={String(run.total_questions)}
          hint="Dataset size for this run"
        />
        <MetricCard
          label="Total cost"
          value={formatCost(run.total_cost_usd)}
          hint="Actual billed cost across the run"
        />
        <MetricCard
          label="Avg latency"
          value={formatLatency(run.avg_latency_ms)}
          hint="Mean end-to-end latency per question"
        />
      </div>
      <p className="text-xs text-muted-foreground">
        Run <span className="font-mono">{run.id}</span> at commit{' '}
        <span className="font-mono">{run.git_sha}</span> &middot; {formatDate(run.created_at)}
      </p>
    </div>
  );
}

export default async function EvalPage(): Promise<JSX.Element> {
  const result = await getLatestEvalRun(requestOrigin());

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Evaluation</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Latest eval-suite run over the curated question dataset.
        </p>
      </div>

      {result.ok ? (
        <RunDetails run={result.data} />
      ) : (
        <NoRunNotice
          message={
            result.status === 404
              ? 'No eval run has been recorded yet. Run the eval suite from backend/eval and refresh this page.'
              : `Could not load the latest eval run (${result.message}). Make sure the backend is running, then refresh.`
          }
        />
      )}
    </div>
  );
}
