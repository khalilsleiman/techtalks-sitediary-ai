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
  onCancel: () => void;
  onReload: () => Promise<void>;
};

export default function DefectApproval({ defect, csrfToken, onApproved, onCancel, onReload }: Props) {
  const [description, setDescription] = useState(defect.description);
  const [category, setCategory] = useState(defect.category ?? "");
  const [error, setError] = useState("");
  const [stale, setStale] = useState(false);
  const [busy, setBusy] = useState(false);
  const pending = useRef<{ body: string; key: string } | null>(null);
  const submitting = useRef(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current || !csrfToken || stale || !description.trim()) return;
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
      setError(reason instanceof Error ? reason.message : "Unable to approve this defect.");
      if (reason instanceof ApiError && reason.status === 409) setStale(true);
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  async function reload() {
    setBusy(true);
    try {
      await onReload();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to reload this defect.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} aria-label="Review draft for approval" className="mt-4 grid gap-3 border-t border-slate-200 pt-4">
      <label className="text-sm font-semibold">Final description
        <textarea required maxLength={4000} rows={3} disabled={busy || stale} value={description}
          onChange={(event) => setDescription(event.target.value)} className="mt-1 block w-full rounded border p-2 font-normal" />
      </label>
      <label className="text-sm font-semibold">Category (optional)
        <input value={category} disabled={busy || stale} onChange={(event) => setCategory(event.target.value)}
          className="mt-1 block w-full rounded border p-2 font-normal" />
      </label>
      <p className="text-sm text-slate-600">Approving confirms the description, site area and original evidence for contractor assignment.</p>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      <div className="flex flex-wrap gap-4">
        {stale && <button type="button" disabled={busy} onClick={reload} className="underline">Reload latest defect</button>}
        <button disabled={busy || stale || !csrfToken || !description.trim()}
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
          Approve defect
        </button>
        <button type="button" disabled={busy} onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}
