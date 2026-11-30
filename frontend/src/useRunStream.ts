import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import type { Run, RunEvent } from "./types";

const EVENT_TYPES = [
  "run_started",
  "run_resumed",
  "stage_started",
  "stage_log",
  "stage_completed",
  "run_paused",
  "run_completed",
  "run_failed",
  "review_submitted",
];

/** Subscribes to a run's SSE stream. Every event is appended to `events`; structural events
 * trigger a refetch of the full run so the panels stay in sync with the backend state. */
export function useRunStream(runId: string) {
  const [run, setRun] = useState<Run | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const refetchTimer = useRef<number | undefined>(undefined);

  const refetch = useCallback(() => {
    api.getRun(runId).then(setRun).catch(console.error);
  }, [runId]);

  useEffect(() => {
    setEvents([]);
    refetch();
    const es = new EventSource(api.eventsUrl(runId));
    es.onopen = () => setConnected(true);
    es.onerror = () => setConnected(false); // EventSource auto-reconnects with Last-Event-ID
    const onEvent = (e: MessageEvent) => {
      const ev: RunEvent = JSON.parse(e.data);
      setEvents((prev) => (prev.some((p) => p.seq === ev.seq) ? prev : [...prev, ev]));
      if (ev.type !== "stage_log") {
        window.clearTimeout(refetchTimer.current);
        refetchTimer.current = window.setTimeout(refetch, 80);
      }
    };
    EVENT_TYPES.forEach((t) => es.addEventListener(t, onEvent));
    return () => es.close();
  }, [runId, refetch]);

  return { run, events, connected, refetch };
}
