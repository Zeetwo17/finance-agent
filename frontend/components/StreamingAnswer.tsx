'use client';

import { useMemo, type JSX, type ReactNode } from 'react';

import { markerKey } from '@/lib/utils';
import type { CitationEventData } from '@/lib/types';

interface StreamingAnswerProps {
  text: string;
  citations: CitationEventData[];
  isStreaming: boolean;
  /** Scroll to / highlight the citation card matching this marker. */
  onJumpToCitation: (marker: string) => void;
  /** Open the SourceViewer for a citation (footnote double-click). */
  onOpenSource: (citation: CitationEventData) => void;
}

const MARKER_PATTERN = /\[chunk:([^\]]+)\]/g;

function findCitation(
  citations: CitationEventData[],
  ref: string,
): CitationEventData | null {
  const fullKey = markerKey(`chunk:${ref}`);
  const bareKey = markerKey(ref);
  return (
    citations.find((c) => {
      const key = markerKey(c.marker);
      return key === fullKey || key === bareKey;
    }) ?? null
  );
}

/** Parse inline markdown (bold, inline code) and citation markers into ReactNodes. */
function parseInline(
  segment: string,
  citations: CitationEventData[],
  onJumpToCitation: (marker: string) => void,
  onOpenSource: (citation: CitationEventData) => void,
  keyBase: number,
): { nodes: ReactNode[]; nextKey: number } {
  const nodes: ReactNode[] = [];
  let key = keyBase;

  // Combined regex: bold (**text**), inline code (`text`), or citation markers
  const inlinePattern = /(\*\*(.+?)\*\*)|(`([^`]+?)`)|(\[chunk:([^\]]+)\])/g;
  let cursor = 0;
  let match: RegExpExecArray | null;

  while ((match = inlinePattern.exec(segment)) !== null) {
    // Push text before this match
    if (match.index > cursor) {
      nodes.push(<span key={key++}>{segment.slice(cursor, match.index)}</span>);
    }

    if (match[1] !== undefined) {
      // Bold: **text**
      nodes.push(
        <strong key={key++} className="font-semibold text-foreground">
          {match[2]}
        </strong>,
      );
    } else if (match[3] !== undefined) {
      // Inline code: `text`
      nodes.push(
        <code
          key={key++}
          className="rounded bg-muted px-1.5 py-0.5 font-mono text-[0.8em] text-foreground"
        >
          {match[4]}
        </code>,
      );
    } else if (match[5] !== undefined) {
      // Citation marker: [chunk:N]
      const ref = match[6];
      const citation = findCitation(citations, ref);
      nodes.push(
        <button
          key={key++}
          type="button"
          onClick={() => onJumpToCitation(`chunk:${ref}`)}
          onDoubleClick={() => {
            if (citation !== null) onOpenSource(citation);
          }}
          title={
            citation !== null
              ? `${citation.ticker} ${citation.filing_type} (${citation.filing_date}) — click to locate, double-click to open source`
              : 'Citation pending'
          }
          className="relative -top-1 mx-0.5 inline-flex h-5 min-w-[1.25rem] items-center justify-center rounded-full bg-primary/10 px-1.5 align-baseline text-[0.65rem] font-bold tabular-nums text-primary transition-all hover:bg-primary/20 hover:shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {ref}
        </button>,
      );
    }
    cursor = match.index + match[0].length;
  }

  if (cursor < segment.length) {
    nodes.push(<span key={key++}>{segment.slice(cursor)}</span>);
  }

  return { nodes, nextKey: key };
}

interface ParsedBlock {
  type: 'heading' | 'list-item' | 'paragraph' | 'blank';
  level?: number; // heading level (2 or 3)
  content: string;
}

function parseBlocks(text: string): ParsedBlock[] {
  const lines = text.split('\n');
  const blocks: ParsedBlock[] = [];

  for (const line of lines) {
    const trimmed = line.trimEnd();

    if (trimmed === '') {
      blocks.push({ type: 'blank', content: '' });
      continue;
    }

    // Headings: ### or ##
    const headingMatch = /^(#{2,3})\s+(.+)$/.exec(trimmed);
    if (headingMatch !== null) {
      blocks.push({
        type: 'heading',
        level: headingMatch[1].length,
        content: headingMatch[2],
      });
      continue;
    }

    // List items: - text or * text or 1. text
    const listMatch = /^(?:[-*•]|\d+[.)]) +(.+)$/.exec(trimmed);
    if (listMatch !== null) {
      blocks.push({ type: 'list-item', content: listMatch[1] });
      continue;
    }

    // **Bold heading-like lines** (e.g. "**Geopolitical & Macro Risks**")
    const boldLineMatch = /^\*\*(.+?)\*\*\s*$/.exec(trimmed);
    if (boldLineMatch !== null) {
      blocks.push({ type: 'heading', level: 3, content: boldLineMatch[1] });
      continue;
    }

    blocks.push({ type: 'paragraph', content: trimmed });
  }

  return blocks;
}

/**
 * Renders the streamed answer with rich markdown formatting, converting
 * `**bold**` to styled text, headings to section headers, `- item` to
 * styled list items, and `[chunk:N]` markers to interactive citation pills.
 */
export function StreamingAnswer({
  text,
  citations,
  isStreaming,
  onJumpToCitation,
  onOpenSource,
}: StreamingAnswerProps): JSX.Element {
  const renderedContent = useMemo(() => {
    if (text.length === 0) return null;

    const blocks = parseBlocks(text);
    const elements: ReactNode[] = [];
    let key = 0;
    let inList = false;
    let listItems: ReactNode[] = [];

    const flushList = () => {
      if (listItems.length > 0) {
        elements.push(
          <ul key={key++} className="my-2 space-y-1.5 pl-1">
            {listItems}
          </ul>,
        );
        listItems = [];
      }
      inList = false;
    };

    for (const block of blocks) {
      if (block.type !== 'list-item' && inList) {
        flushList();
      }

      switch (block.type) {
        case 'blank':
          if (!inList) {
            elements.push(<div key={key++} className="h-3" />);
          }
          break;

        case 'heading': {
          const { nodes, nextKey } = parseInline(
            block.content,
            citations,
            onJumpToCitation,
            onOpenSource,
            key,
          );
          key = nextKey;
          if (block.level === 2) {
            elements.push(
              <h2
                key={key++}
                className="mb-2 mt-5 border-b border-border/50 pb-2 text-base font-bold tracking-tight text-foreground first:mt-0"
              >
                {nodes}
              </h2>,
            );
          } else {
            elements.push(
              <h3
                key={key++}
                className="mb-1.5 mt-4 flex items-center gap-2 text-sm font-semibold text-foreground/90 first:mt-0"
              >
                <span className="inline-block h-3.5 w-1 rounded-full bg-primary/60" />
                {nodes}
              </h3>,
            );
          }
          break;
        }

        case 'list-item': {
          inList = true;
          const { nodes, nextKey } = parseInline(
            block.content,
            citations,
            onJumpToCitation,
            onOpenSource,
            key,
          );
          key = nextKey;
          listItems.push(
            <li key={key++} className="flex items-start gap-2.5 text-sm leading-7 text-foreground/85">
              <span className="mt-[0.7rem] h-1.5 w-1.5 shrink-0 rounded-full bg-primary/40" />
              <span className="flex-1">{nodes}</span>
            </li>,
          );
          break;
        }

        case 'paragraph': {
          const { nodes, nextKey } = parseInline(
            block.content,
            citations,
            onJumpToCitation,
            onOpenSource,
            key,
          );
          key = nextKey;
          elements.push(
            <p key={key++} className="text-sm leading-7 text-foreground/85">
              {nodes}
            </p>,
          );
          break;
        }
      }
    }

    if (inList) flushList();

    return elements;
  }, [text, citations, onJumpToCitation, onOpenSource]);

  const isEmpty = text.length === 0;

  return (
    <div className="relative">
      {isEmpty && !isStreaming ? (
        <div className="flex flex-col items-center gap-3 py-8 text-center">
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-muted">
            <svg
              className="h-5 w-5 text-muted-foreground"
              fill="none"
              viewBox="0 0 24 24"
              strokeWidth={1.5}
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M7.5 8.25h9m-9 3H12m-9.75 1.51c0 1.6 1.123 2.994 2.707 3.227 1.129.166 2.27.293 3.423.379.35.026.67.21.865.501L12 21l2.755-4.133a1.14 1.14 0 01.865-.501 48.172 48.172 0 003.423-.379c1.584-.233 2.707-1.626 2.707-3.228V6.741c0-1.602-1.123-2.995-2.707-3.228A48.394 48.394 0 0012 3c-2.392 0-4.744.175-7.043.513C3.373 3.746 2.25 5.14 2.25 6.741v6.018z"
              />
            </svg>
          </div>
          <p className="text-sm text-muted-foreground">No answer yet.</p>
        </div>
      ) : (
        <div className="space-y-0.5">
          {renderedContent}
        </div>
      )}
      {isStreaming ? (
        <span
          aria-hidden="true"
          className="ml-1 inline-block h-4 w-[2px] animate-caret-blink rounded-sm bg-primary align-middle"
        />
      ) : null}
    </div>
  );
}
