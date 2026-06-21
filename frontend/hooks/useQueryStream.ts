'use client';

import { useCallback, useEffect, useRef, useState } from 'react';

import { streamQuery } from '@/lib/api';
import type { CitationEventData, DoneEventData } from '@/lib/types';

export interface QueryStreamState {
  /** Latest pipeline stage from `status` events (null before the first one). */
  status: string | null;
  /** Accumulated answer text from `token` events. */
  answerText: string;
  /** Citations collected so far, upserted by marker. */
  citations: CitationEventData[];
  /** Final stats from the `done` event, or null while streaming. */
  done: DoneEventData | null;
  /** Error message from an `error` event or transport failure. */
  error: string | null;
  /** True from start() until done/error/abort. */
  isStreaming: boolean;
}

const INITIAL_STATE: QueryStreamState = {
  status: null,
  answerText: '',
  citations: [],
  done: null,
  error: null,
  isStreaming: false,
};

export interface UseQueryStream {
  state: QueryStreamState;
  /** Start streaming an answer for `question`, aborting any active stream. */
  start: (question: string) => void;
  /** Reset state and re-run the same flow (alias of start). */
  restart: (question: string) => void;
  /** Abort the active stream, if any. */
  stop: () => void;
}

export function useQueryStream(): UseQueryStream {
  const [state, setState] = useState<QueryStreamState>(INITIAL_STATE);
  const controllerRef = useRef<AbortController | null>(null);

  const stop = useCallback((): void => {
    controllerRef.current?.abort();
    controllerRef.current = null;
  }, []);

  const start = useCallback((question: string): void => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;

    setState({ ...INITIAL_STATE, isStreaming: true, status: 'starting' });

    void streamQuery(
      question,
      {
        onStatus: (data) => {
          setState((s) => ({ ...s, status: data.stage }));
        },
        onToken: (data) => {
          setState((s) => ({ ...s, answerText: s.answerText + data.text }));
        },
        onCitation: (data) => {
          setState((s) => {
            const index = s.citations.findIndex((c) => c.marker === data.marker);
            const citations =
              index === -1
                ? [...s.citations, data]
                : s.citations.map((c, i) => (i === index ? data : c));
            return { ...s, citations };
          });
        },
        onDone: (data) => {
          setState((s) => ({ ...s, done: data, status: 'done', isStreaming: false }));
        },
        onError: (data) => {
          setState((s) => ({ ...s, error: data.message, isStreaming: false }));
        },
      },
      controller.signal,
    ).finally(() => {
      // Stream ended without a done/error event (e.g. connection closed).
      if (controllerRef.current === controller) {
        setState((s) => (s.isStreaming ? { ...s, isStreaming: false } : s));
      }
    });
  }, []);

  const restart = useCallback(
    (question: string): void => {
      start(question);
    },
    [start],
  );

  // Abort any in-flight stream on unmount.
  useEffect(() => stop, [stop]);

  return { state, start, restart, stop };
}
