"use client";

import { useEffect, useRef, useState } from "react";
import { PhotoPreview } from "./inspection-photos";
import { useAuth } from "../contexts/auth-context";
import { ApiError, apiRequest, apiUrl } from "../lib/api";

type Attempt = {
  submission_id: string;
  attempt_no: number;
  submitted_at: string;
  notes: string | null;
  rejection_reason: string | null;
  decision: string | null;
  reviewed_at: string | null;
  photo_ids: string[];
};

type Props = {
  defectId: string;
  reference: string;
  canReview: boolean;
  version: number;
  onChanged: (result: { status: string; version: number }) => void;
  onReload: () => Promise<void>;
};

export default function RepairAttempts({ defectId, reference, canReview, version, onChanged, onReload }: Props) {
  const { csrfToken } = useAuth();
  const [attempts, setAttempts] = useState<Attempt[] | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [reason, setReason] = useState("");
  const [reviewError, setReviewError] = useState("");
  const [stale, setStale] = useState(false);
  const [busy, setBusy] = useState(false);
  const sending = useRef(false);
  const pending = useRef<{ body: string; key: string } | null>(null);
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

  async function decide(attempt: Attempt, decision: "Rejected" | "Verified") {
    if (sending.current || busy || stale || !canReview || !csrfToken) return;
    const trimmed = reason.trim();
    if (decision === "Rejected" && !trimmed) {
      setReviewError("Enter a reason for rejecting this repair.");
      return;
    }
    const body = JSON.stringify({
      decision,
      expected_version: version,
      ...(decision === "Rejected" ? { rejection_reason: trimmed } : {}),
    });
    // Same key for a retry of the same decision, so it is never recorded twice.
    if (pending.current?.body !== body) pending.current = { body, key: crypto.randomUUID() };
    sending.current = true;
    setBusy(true);
    setReviewError("");
    try {
      const { data } = await apiRequest<{ data: { status: string; version: number } }>(`${path}/${attempt.submission_id}/review`, {
        method: "PUT", body, csrfToken, headers: { "Idempotency-Key": pending.current.key },
      });
      pending.current = null;
      setReason("");
      onChanged(data.data);
    } catch (reason) {
      sending.current = false;
      setBusy(false);
      setReviewError(reason instanceof ApiError ? reason.message : "Review not confirmed. Retry the same decision.");
      if (reason instanceof ApiError && reason.status === 409) setStale(true);
    }
  }

  async function reload() {
    if (busy) return;
    setBusy(true);
    setReviewError("");
    try {
      await onReload();
      setStale(false);
    } catch (error) {
      setReviewError(error instanceof Error ? error.message : "Unable to reload this defect.");
    } finally {
      setBusy(false);
    }
  }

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
              {attempt.rejection_reason && (
                <p className="mt-1 whitespace-pre-wrap [overflow-wrap:anywhere] text-sm text-red-800">Rejection reason: {attempt.rejection_reason}</p>
              )}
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
              {canReview && attempt === attempts.at(-1) && attempt.decision === null && (
                <div className="mt-3 grid gap-2 border-t border-slate-200 pt-3">
                  <label htmlFor={`reason-${attempt.submission_id}`} className="text-sm font-semibold">
                    Rejection reason <span className="font-normal text-slate-500">(required to reject)</span>
                  </label>
                  <textarea id={`reason-${attempt.submission_id}`} rows={2} maxLength={2000} value={reason}
                    disabled={busy || stale} onChange={(event) => setReason(event.target.value)}
                    className="block w-full rounded border p-2 text-sm" />
                  {busy && !stale && <p role="status">Saving review…</p>}
                  {reviewError && <p role="alert" className="text-sm text-red-700">{reviewError}</p>}
                  <div className="flex flex-wrap gap-3">
                    {stale ? (
                      <button type="button" className="underline" disabled={busy} onClick={reload}>
                        {busy ? "Reloading…" : "Reload latest defect"}
                      </button>
                    ) : (
                      <>
                        <button type="button" disabled={busy || !csrfToken} onClick={() => decide(attempt, "Verified")}
                          className="rounded-lg bg-emerald-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
                          Verify and close
                        </button>
                        <button type="button" disabled={busy || !csrfToken || !reason.trim()} onClick={() => decide(attempt, "Rejected")}
                          className="rounded-lg bg-red-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
                          Reject repair
                        </button>
                      </>
                    )}
                  </div>
                </div>
              )}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
