"use client";

import { useEffect, useState } from "react";
import { PhotoPreview } from "./inspection-photos";
import { apiRequest, apiUrl } from "../lib/api";

type Attempt = {
  submission_id: string;
  attempt_no: number;
  submitted_at: string;
  notes: string | null;
  decision: string | null;
  reviewed_at: string | null;
  photo_ids: string[];
};

export default function RepairAttempts({ defectId, reference }: { defectId: string; reference: string }) {
  const [attempts, setAttempts] = useState<Attempt[] | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const path = `/defects/${defectId}/repair-submissions`;

  useEffect(() => {
    const controller = new AbortController();
    apiRequest<Attempt[]>(path, { signal: controller.signal })
      .then(({ data }) => { if (!controller.signal.aborted) setAttempts(data); })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Unable to load repairs.");
      });
    return () => controller.abort();
  }, [path, retry]);

  return (
    <section aria-label="Repair attempts" className="my-4">
      <h4 className="mb-2 text-sm font-semibold">Repair attempts</h4>
      {error ? (
        <p role="alert" className="text-sm text-red-700">
          {error}{" "}
          <button type="button" className="underline" onClick={() => { setError(""); setRetry((n) => n + 1); }}>Retry</button>
        </p>
      ) : attempts === null ? (
        <p role="status">Loading repairs…</p>
      ) : attempts.length === 0 ? (
        <p className="text-sm text-slate-600">No repair submitted yet.</p>
      ) : (
        <ol className="grid gap-4">
          {attempts.map((attempt) => (
            <li key={attempt.submission_id} className="rounded-lg border border-slate-200 p-3">
              <p className="text-sm font-semibold">
                Attempt {attempt.attempt_no} · {new Date(attempt.submitted_at).toLocaleString()}
                {" · "}{attempt.decision ?? "Waiting for review"}
              </p>
              {attempt.notes && <p className="mt-1 whitespace-pre-wrap [overflow-wrap:anywhere] text-sm">{attempt.notes}</p>}
              <ul className="mt-2 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
                {attempt.photo_ids.map((photoId, index) => (
                  <li key={photoId}>
                    <PhotoPreview
                      url={apiUrl(`${path}/${attempt.submission_id}/photos/${photoId}`)}
                      label={`Repair photograph ${index + 1}, attempt ${attempt.attempt_no}, ${reference}`}
                    />
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
