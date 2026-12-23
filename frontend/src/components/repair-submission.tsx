"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useAuth } from "../contexts/auth-context";
import { ApiError, apiRequest } from "../lib/api";

const maxFiles = 5;
const maxFileBytes = 10 * 1024 * 1024;
const maxNotes = 4000;

type Props = {
  projectId: string;
  defectId: string;
  onSubmitted: () => void;
};

export default function RepairSubmission({ projectId, defectId, onSubmitted }: Props) {
  const { csrfToken } = useAuth();
  const [version, setVersion] = useState<number | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");
  const [stale, setStale] = useState(false);
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  const pending = useRef<{ files: File[]; notes: string; key: string } | null>(null);

  // The submission must send the defect's current version.
  useEffect(() => {
    const controller = new AbortController();
    apiRequest<{ version: number }>(`/projects/${projectId}/defects/${defectId}`, { signal: controller.signal })
      .then(({ data }) => { if (!controller.signal.aborted) setVersion(data.version); })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Unable to load this defect.");
      });
    return () => controller.abort();
  }, [projectId, defectId, reload]);

  function addFiles(chosen: File[]) {
    if (files.length + chosen.length > maxFiles) {
      setError("Select at most five photographs.");
      return;
    }
    for (const file of chosen) {
      if (file.size === 0 || file.size > maxFileBytes) {
        setError(`${file.name} must be nonempty and 10 MiB or smaller.`);
        return;
      }
      if (file.type && !["image/jpeg", "image/png"].includes(file.type)) {
        setError(`${file.name} must be a JPEG or PNG photograph.`);
        return;
      }
    }
    setFiles([...files, ...chosen]);
    setError("");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || stale || !csrfToken || version === null) return;
    if (files.length === 0) {
      setError("Add an after-repair photo before submitting.");
      return;
    }
    // Same key for a retry of the same submission, so it is never recorded twice.
    if (!pending.current || pending.current.files !== files || pending.current.notes !== notes) {
      pending.current = { files, notes, key: crypto.randomUUID() };
    }
    const form = new FormData();
    form.append("expected_version", String(version));
    if (notes.trim()) form.append("notes", notes.trim());
    for (const file of files) form.append("photos", file);

    setBusy(true);
    setError("");
    try {
      await apiRequest(`/defects/${defectId}/repair-submissions`, {
        method: "POST", body: form, csrfToken, headers: { "Idempotency-Key": pending.current.key },
      });
      pending.current = null;
      setFiles([]);
      setNotes("");
      onSubmitted();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to submit the repair.");
      if (reason instanceof ApiError && reason.status === 409) setStale(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} aria-label="Submit repair" className="grid gap-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <h2 className="font-bold">Submit repair</h2>
      <div>
        <label htmlFor="repair-photos" className="text-sm font-semibold">After-repair photographs</label>
        <p id="repair-photo-limits" className="text-sm text-slate-600">At least one. JPEG or PNG, up to five, 10 MiB each.</p>
        <input id="repair-photos" type="file" multiple accept="image/jpeg,image/png"
          aria-describedby="repair-photo-limits" disabled={busy || stale}
          className="mt-2 block w-full text-sm file:mr-3 file:rounded file:border file:px-3 file:py-1"
          onChange={(event) => { addFiles(Array.from(event.target.files ?? [])); event.target.value = ""; }} />
        {files.length > 0 && (
          <ul aria-label="Selected photographs" className="mt-2 space-y-1 text-sm">
            {files.map((file, index) => (
              <li key={`${index}-${file.name}`} className="flex justify-between gap-2">
                <span className="break-all">{file.name}</span>
                <button type="button" disabled={busy} className="underline"
                  onClick={() => { setFiles(files.filter((_, i) => i !== index)); setError(""); }}>Remove</button>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div>
        <label htmlFor="repair-notes" className="text-sm font-semibold">Notes <span className="font-normal text-slate-500">(optional)</span></label>
        <textarea id="repair-notes" rows={3} maxLength={maxNotes} disabled={busy || stale} value={notes}
          onChange={(event) => setNotes(event.target.value)} className="mt-1 block w-full rounded border p-2" />
      </div>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      <div className="flex flex-wrap gap-4">
        {stale && (
          <button type="button" disabled={busy} className="underline"
            onClick={() => { setStale(false); setError(""); setReload((n) => n + 1); onSubmitted(); }}>
            Reload latest defect
          </button>
        )}
        <button disabled={busy || stale || !csrfToken || version === null || files.length === 0}
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
          {busy ? "Submitting…" : "Submit repair"}
        </button>
      </div>
    </form>
  );
}