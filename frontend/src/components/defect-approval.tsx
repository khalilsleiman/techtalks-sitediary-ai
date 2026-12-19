import { useRef, useState, type FormEvent } from "react";
import { ApiError, apiRequest } from "../lib/api";

type ApprovedDefect = {
  defect_id: string;
  description: string;
  category: string | null;
  status: "Approved";
  version: number;
};

type Props = {
  defect: { id: string; description: string; category: string | null; version: number };
  csrfToken: string | null;
  onApproved: (result: ApprovedDefect) => void;
  onCancel: (stale: boolean) => void;
  onReload: () => Promise<void>;
};

export default function DefectApproval({ defect, csrfToken, onApproved, onCancel, onReload }: Props) {
  const [description, setDescription] = useState(defect.description);
  const [category, setCategory] = useState(defect.category ?? "");
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState("");
  const [stale, setStale] = useState(false);
  const [busy, setBusy] = useState(false);
  const pending = useRef<{ body: string; key: string } | null>(null);
  const submitting = useRef(false);
  const invalid = !description.trim();
  const disabled = busy || stale || !csrfToken || invalid || !confirmed;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current || disabled) return;
    const body = JSON.stringify({
      expected_version: defect.version, description: description.trim(), category: category.trim() || null,
    });
    if (pending.current?.body !== body) pending.current = { body, key: crypto.randomUUID() };
    submitting.current = true;
    setBusy(true);
    setError("");
    try {
      const { data } = await apiRequest<{ data: ApprovedDefect }>(`/defects/${defect.id}/approval`, {
        method: "POST", csrfToken, body, headers: { "Idempotency-Key": pending.current.key },
      });
      onApproved(data.data);
    } catch (reason) {
      if (reason instanceof ApiError) {
        setError(reason.message);
        if (reason.status === 409) setStale(true);
      } else {
        setError("Approval could not be confirmed. Check your connection and retry without changing the review.");
      }
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  async function reload() {
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    try {
      await onReload();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to reload this defect.");
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  function resetConfirmation() {
    setConfirmed(false);
    setError("");
  }

  return (
    <form onSubmit={submit} aria-label="Review draft for approval" aria-busy={busy}
      className="mt-4 grid min-w-0 gap-4 border-t border-slate-200 pt-4">
      <h3 className="font-semibold">Review for approval</h3>
      <label className="min-w-0 text-sm font-semibold">Final description
        <textarea required maxLength={4000} rows={3} disabled={busy} readOnly={stale}
          aria-invalid={invalid} aria-describedby={invalid ? "approval-description-error" : undefined}
          value={description} onChange={(event) => {
            setDescription(event.target.value);
            resetConfirmation();
          }} className="mt-1 block w-full rounded-lg border border-slate-300 p-2 font-normal" />
      </label>
      {invalid && <p role="alert" id="approval-description-error" className="text-sm text-red-700">
        Enter a final description before approving this defect.
      </p>}
      <label className="min-w-0 text-sm font-semibold">Category (optional)
        <input value={category} disabled={busy} readOnly={stale} onChange={(event) => {
          setCategory(event.target.value);
          resetConfirmation();
        }} className="mt-1 block w-full rounded-lg border border-slate-300 p-2 font-normal" />
      </label>
      <label className="flex items-start gap-2 text-sm text-slate-700">
        <input type="checkbox" required checked={confirmed} disabled={busy || stale || invalid}
          onChange={(event) => setConfirmed(event.target.checked)}
          className="mt-0.5 size-4 shrink-0 accent-slate-900" />
        I reviewed the site area, original photographs and final description. Approval ends draft editing.
      </label>
      {error && <p role="alert" className="text-sm font-medium text-red-700">{error}</p>}
      {stale && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-950">
        Copy any unsaved text before reloading. Reload replaces this review with the latest saved details.
      </p>}
      <div className="flex flex-wrap items-center gap-4">
        {stale && <button type="button" disabled={busy} onClick={reload} className="font-semibold underline">
          {busy ? "Reloading…" : "Reload latest defect"}
        </button>}
        <button type="submit" disabled={disabled}
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
          {busy && !stale ? "Approving…" : "Approve defect"}
        </button>
        <button type="button" disabled={busy} onClick={() => onCancel(stale)}>Cancel</button>
      </div>
    </form>
  );
}
