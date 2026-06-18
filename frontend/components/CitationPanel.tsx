'use client';

import type { JSX } from 'react';
import { ExternalLink, FileText, ShieldAlert, ShieldCheck, ShieldX } from 'lucide-react';

import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardHeader } from '@/components/ui/card';
import { cn, markerKey } from '@/lib/utils';
import type { CitationEventData } from '@/lib/types';

interface CitationPanelProps {
  citations: CitationEventData[];
  /** markerKey() of the citation to visually highlight, or null. */
  highlightedKey: string | null;
  /** Open the SourceViewer for this citation. */
  onOpenSource: (citation: CitationEventData) => void;
}

function VerificationBadge({ verified }: { verified: boolean | null }): JSX.Element {
  if (verified === true) {
    return (
      <Badge className="border-transparent bg-green-100 text-green-800 hover:bg-green-100 dark:bg-green-900/40 dark:text-green-300">
        <ShieldCheck className="h-3 w-3" />
        Verified
      </Badge>
    );
  }
  if (verified === false) {
    return (
      <Badge className="border-transparent bg-red-100 text-red-800 hover:bg-red-100 dark:bg-red-900/40 dark:text-red-300">
        <ShieldX className="h-3 w-3" />
        Not supported
      </Badge>
    );
  }
  return (
    <Badge className="border-transparent bg-yellow-100 text-yellow-800 hover:bg-yellow-100 dark:bg-yellow-900/40 dark:text-yellow-300">
      <ShieldAlert className="h-3 w-3" />
      Unverified
    </Badge>
  );
}

/** Vertical list of citation cards; each card opens the SourceViewer. */
export function CitationPanel({
  citations,
  highlightedKey,
  onOpenSource,
}: CitationPanelProps): JSX.Element {
  if (citations.length === 0) {
    return (
      <div className="rounded-xl border border-dashed p-6 text-center text-sm text-muted-foreground">
        Citations will appear here as the agent verifies its claims.
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      {citations.map((citation) => {
        const key = markerKey(citation.marker);
        const isHighlighted = highlightedKey !== null && key === highlightedKey;
        return (
          <Card
            key={`${key}-${citation.chunk_id}`}
            id={`citation-${key}`}
            role="button"
            tabIndex={0}
            onClick={() => onOpenSource(citation)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault();
                onOpenSource(citation);
              }
            }}
            className={cn(
              'cursor-pointer transition-shadow hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
              isHighlighted && 'ring-2 ring-primary',
            )}
          >
            <CardHeader className="flex-row items-center justify-between space-y-0 p-4 pb-2">
              <div className="flex items-center gap-2 text-sm font-medium">
                <Badge variant="outline" className="font-mono text-[0.7rem]">
                  {citation.marker}
                </Badge>
                <span className="inline-flex items-center gap-1 text-muted-foreground">
                  <FileText className="h-3.5 w-3.5" />
                  {citation.ticker} {citation.filing_type} &middot; {citation.filing_date}
                </span>
              </div>
              <VerificationBadge verified={citation.verified} />
            </CardHeader>
            <CardContent className="p-4 pt-1">
              <p className="text-sm leading-6 text-foreground">{citation.claim_text}</p>
              {citation.section !== null && citation.section.length > 0 ? (
                <p className="mt-2 text-xs text-muted-foreground">Section: {citation.section}</p>
              ) : null}
              {citation.url !== null ? (
                <a
                  href={citation.url}
                  target="_blank"
                  rel="noreferrer"
                  onClick={(e) => e.stopPropagation()}
                  className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-primary underline-offset-4 hover:underline"
                >
                  View on SEC EDGAR
                  <ExternalLink className="h-3 w-3" />
                </a>
              ) : null}
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}
