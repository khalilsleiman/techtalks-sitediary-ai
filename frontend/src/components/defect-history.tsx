"use client";

import { useEffect, useState } from "react";
import { apiRequest } from "../lib/api";

export type HistoryEvent = {
  sequence_no: number;
  previous_status: string | null;
  new_status: string;
  actor_name: string;
  changed_at: string;
  attempt_no: number | null;
  rejection_reason: string | null;
};

export default function DefectHistory({ defectId }: { defectId: string }) {
  const [events, setEvents] = useState<HistoryEvent[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    const timer = setTimeout(() => {
      apiRequest<HistoryEvent[]>(`/defects/${defectId}/history`, { signal })
        .then(({ data }) => { if (!signal.aborted) setEvents(data); })
        .catch(() => { if (!signal.aborted) setFailed(true); });
    }, 0);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [defectId, retry]);

  return (
    <section aria-label="Defect history" className="my-4 rounded-lg border border-slate-200 p-4 text-sm">
      <h3 className="font-semibold">Defect history</h3>
      {failed ? (
        <div role="alert">Unable to load history.{" "}
          <button type="button" className="font-semibold underline" onClick={() => {
            setFailed(false);
            setRetry((value) => value + 1);
          }}>Retry</button>
        </div>
      ) : !events ? <p role="status">Loading history…</p>
        : (
          <HistoryTimeline events={events} />
        )}
    </section>
  );
}


export function HistoryTimeline({ events }: { events: HistoryEvent[] }) {
  if (!events.length) return <p>No changes recorded.</p>;
  return (
    <ol className="ml-1 mt-3 border-l border-slate-300">
      {events.map((event) => (
        <li key={event.sequence_no} className="relative break-words pb-4 pl-4 last:pb-0">
          <span className="absolute -left-1 top-1.5 size-2 rounded-full bg-teal-700" />
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-slate-500">#{event.sequence_no}</span>
            {event.previous_status ? event.previous_status + " →" : "Created"}
            <span className="rounded bg-teal-50 px-2 py-0.5 font-medium text-teal-900">{event.new_status}</span>
            {event.attempt_no && <span>Attempt {event.attempt_no}</span>}
          </div>
          <p className="mt-1 text-slate-600">{event.actor_name} ·{" "}
            <time dateTime={event.changed_at}>{new Date(event.changed_at).toLocaleString()}</time>
          </p>
          {event.rejection_reason && <p className="mt-1 whitespace-pre-wrap text-red-800">Reason: {event.rejection_reason}</p>}
        </li>
      ))}
    </ol>
  );
}
