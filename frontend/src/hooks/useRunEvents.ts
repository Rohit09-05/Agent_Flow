/**
 * useRunEvents: subscribes to the SSE stream for a run.
 *
 * - Uses native EventSource.
 * - Auto-reconnects on disconnect, sending Last-Event-ID so the backend
 *   replays any missed events.
 * - Cleans up on unmount.
 * - Calls onEvent for every server-sent event; callers build their own state.
 */

import { useEffect, useRef } from 'react';
import type { SSEEvent, SSEEventType } from '../types';

type EventHandler = (event: SSEEvent) => void;

const TERMINAL_EVENTS: SSEEventType[] = ['run_completed', 'run_failed', 'stream_end'];
const RECONNECT_DELAY_MS = 2000;

export function useRunEvents(
  runId: string | null,
  onEvent: EventHandler,
  active = true,
): void {
  const lastEventIdRef = useRef<number>(0);
  const esRef = useRef<EventSource | null>(null);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const onEventRef = useRef<EventHandler>(onEvent);
  onEventRef.current = onEvent;

  useEffect(() => {
    if (!runId || !active) return;

    let done = false;

    function connect() {
      if (done) return;
      const url = `/api/tasks/${runId}/events?lastEventId=${lastEventIdRef.current}`;
      const es = new EventSource(url);
      esRef.current = es;

      // Listen for all named event types
      const eventTypes: SSEEventType[] = [
        'run_started', 'step_started', 'tool_called', 'tool_result',
        'step_validated', 'step_completed', 'step_failed', 'step_retried',
        'run_completed', 'run_failed', 'followup_complete', 'followup_failed',
        'stream_end',
      ];

      eventTypes.forEach((type) => {
        es.addEventListener(type, (e: MessageEvent) => {
          const eventId = parseInt(e.lastEventId || '0', 10);
          if (eventId > 0) lastEventIdRef.current = eventId;

          let data: Record<string, unknown> = {};
          try {
            data = JSON.parse(e.data);
          } catch { /* ignore */ }

          const sseEvent: SSEEvent = {
            event_id: eventId,
            event_type: type,
            data,
            created_at: new Date().toISOString(),
          };
          onEventRef.current(sseEvent);

          if (TERMINAL_EVENTS.includes(type)) {
            done = true;
            es.close();
          }
        });
      });

      es.onerror = () => {
        es.close();
        if (!done) {
          reconnectTimerRef.current = setTimeout(connect, RECONNECT_DELAY_MS);
        }
      };
    }

    connect();

    return () => {
      done = true;
      esRef.current?.close();
      if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current);
    };
  }, [runId, active]);
}
