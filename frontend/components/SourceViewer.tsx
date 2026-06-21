'use client';

import { useEffect, useState, type JSX } from 'react';
import { ExternalLink, Loader2 } from 'lucide-react';

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { ScrollArea } from '@/components/ui/scroll-area';
import { Separator } from '@/components/ui/separator';
import { getChunk } from '@/lib/api';
import type { ChunkOut, CitationEventData } from '@/lib/types';

interface SourceViewerProps {
  /** Citation whose source chunk to display; null keeps the dialog closed. */
  citation: CitationEventData | null;
  onClose: () => void;
}

type ChunkFetchState =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; chunk: ChunkOut };

function MetaItem({ label, value }: { label: string; value: string }): JSX.Element {
  return (
    <div className="min-w-0">
      <dt className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
        {label}
      </dt>
      <dd className="truncate text-sm text-foreground" title={value}>
        {value}
      </dd>
    </div>
  );
}

/** Dialog that fetches GET /api/chunks/{id} on open and shows the source. */
export function SourceViewer({ citation, onClose }: SourceViewerProps): JSX.Element {
  const [state, setState] = useState<ChunkFetchState>({ status: 'idle' });
  const chunkId = citation === null ? null : citation.chunk_id;

  useEffect(() => {
    if (chunkId === null) {
      setState({ status: 'idle' });
      return;
    }
    let cancelled = false;
    setState({ status: 'loading' });
    void getChunk(chunkId).then((result) => {
      if (cancelled) return;
      if (result.ok) {
        setState({ status: 'ready', chunk: result.data });
      } else {
        setState({ status: 'error', message: result.message });
      }
    });
    return () => {
      cancelled = true;
    };
  }, [chunkId]);

  return (
    <Dialog
      open={citation !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>
            {citation !== null
              ? `${citation.ticker} ${citation.filing_type} — source chunk`
              : 'Source chunk'}
          </DialogTitle>
          <DialogDescription>
            {citation !== null
              ? `Cited as ${citation.marker} · filed ${citation.filing_date}`
              : ''}
          </DialogDescription>
        </DialogHeader>

        {state.status === 'loading' ? (
          <div className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" />
            Loading source chunk...
          </div>
        ) : null}

        {state.status === 'error' ? (
          <p className="py-4 text-sm text-destructive">
            Failed to load source chunk: {state.message}
          </p>
        ) : null}

        {state.status === 'ready' ? (
          <div className="flex flex-col gap-4">
            <dl className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-3">
              <MetaItem label="Section" value={state.chunk.section ?? 'Unknown'} />
              <MetaItem label="Chunk index" value={String(state.chunk.chunk_index)} />
              <MetaItem label="Tokens" value={String(state.chunk.token_count)} />
              <MetaItem label="Filing type" value={state.chunk.filing.filing_type} />
              <MetaItem label="Filing date" value={state.chunk.filing.filing_date} />
              <MetaItem
                label="Period end"
                value={state.chunk.filing.period_end ?? 'Not reported'}
              />
            </dl>
            {state.chunk.filing.url !== null ? (
              <a
                href={state.chunk.filing.url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex w-fit items-center gap-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
              >
                View full filing on SEC EDGAR
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            ) : null}
            <Separator />
            <ScrollArea className="h-72 rounded-md border bg-muted/30 p-4">
              <p className="whitespace-pre-wrap font-mono text-xs leading-6 text-foreground">
                {state.chunk.text}
              </p>
            </ScrollArea>
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
