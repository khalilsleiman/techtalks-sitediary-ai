import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, apiRequest } from "../lib/api";

type Contractor = { user_id: string; full_name: string; email: string };

type AssignmentResult = {
  assignment_id: string;
  defect_id: string;
  contractor_id: string;
  assigned_by: string;
  assigned_at: string;
  due_date: string;
  kind: "initial" | "reassignment";
  previous_assignment_id: string | null;
  status: "Assigned" | "Rejected";
  version: number;
};

type Props = {
  projectId: string;
  options: ContractorOptions;
  defect: { id: string; status: string; version: number };
  csrfToken: string | null;
  onAssigned: (result: AssignmentResult) => void;
  onReload: () => Promise<void>;
};

type ContractorOptions = { contractors: Contractor[] | null; error: string };

export function canAssign(status: string) {
  return status === "Approved" || status === "Assigned" || status === "Rejected";
}

// Share one request across expanded defects in this authenticated register.
export function useContractors(projectId: string, session: string | null, enabled: boolean, revision: number): ContractorOptions {
  const [result, setResult] = useState<(ContractorOptions & {
    projectId: string;
    session: string;
    revision: number;
  }) | null>(null);

  useEffect(() => {
    if (!enabled || !session) return;
    const controller = new AbortController();
    apiRequest<Contractor[]>(`/projects/${projectId}/contractors`, { signal: controller.signal })
      .then(({ data }) => {
        if (!controller.signal.aborted) setResult({ projectId, session, revision, contractors: data, error: "" });
      })
      .catch((reason) => {
        if (!controller.signal.aborted) setResult({
          projectId, session, revision, contractors: null,
          error: reason instanceof Error ? reason.message : "Unable to load contractors.",
        });
      });
    return () => controller.abort();
  }, [enabled, projectId, session, revision]);

  return enabled && result?.projectId === projectId && result.session === session && result.revision === revision
    ? result : { contractors: null, error: "" };
}

type AssignmentDetails = { contractor_name: string; due_date: string; assigned_at: string };

export function CurrentAssignment({ path }: { path: string }) {
  const [details, setDetails] = useState<AssignmentDetails | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    apiRequest<AssignmentDetails>(path, { signal: controller.signal })
      .then(({ data }) => {
        if (!controller.signal.aborted) setDetails(data);
      })
      .catch(() => {
        if (!controller.signal.aborted) setError("Current assignment unavailable. Reopen the defect to retry.");
      });
    return () => controller.abort();
  }, [path]);

  if (error) return <p role="alert" className="mt-3 text-red-700">{error}</p>;
  if (!details) return <p role="status">Loading assignment…</p>;
  return (
    <section aria-label="Current assignment" className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-4">
      <h4 className="text-sm font-semibold">Current assignment</h4>
      <dl className="mt-2 grid gap-3 text-sm sm:grid-cols-3">
        <div><dt className="text-slate-600">Contractor</dt>
          <dd className="break-words font-semibold">{details.contractor_name}</dd></div>
        <div><dt className="text-slate-600">Due date</dt>
          <dd><time dateTime={details.due_date}>{details.due_date}</time></dd></div>
        <div><dt className="text-slate-600">Assigned at</dt>
          <dd><time dateTime={details.assigned_at}>{new Date(details.assigned_at).toLocaleString()}</time></dd></div>
      </dl>
    </section>
  );
}

function utcToday() {
  return new Date().toISOString().slice(0, 10);
}

export default function DefectAssignment({ projectId, options, defect, csrfToken, onAssigned, onReload }: Props) {
  const { contractors } = options;
  const [minimum, setMinimum] = useState(utcToday);
  const [selection, setContractorId] = useState("");
  const contractorId = contractors?.some((c) => c.user_id === selection) ? selection : "";
  const [dueDate, setDueDate] = useState("");
  const [error, setError] = useState("");
  const [stale, setStale] = useState(false);
  const [busy, setBusy] = useState(false);
  const pending = useRef<{ body: string; key: string } | null>(null);
  const submitting = useRef(false);

  useEffect(() => {
    // Keep an open form valid across UTC midnight and suspended tabs.
    const update = () => setMinimum(utcToday());
    const timer = window.setTimeout(update, 86400000 - Date.now() % 86400000);
    window.addEventListener("focus", update);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("focus", update);
    };
  }, [minimum]);

  const reassign = defect.status !== "Approved";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current || !csrfToken || stale || !contractorId || !dueDate) return;
    if (dueDate < utcToday()) {
      setError("The due date cannot be in the past.");
      return;
    }
    const body = JSON.stringify({ contractor_id: contractorId, due_date: dueDate, expected_version: defect.version });
    // Same key for a retry of the same request, so it is never recorded twice.
    if (pending.current?.body !== body) pending.current = { body, key: crypto.randomUUID() };
    submitting.current = true;
    setBusy(true);
    setError("");
    try {
      const { data } = await apiRequest<{ data: AssignmentResult }>(`/defects/${defect.id}/assignment`, {
        method: "POST", csrfToken, body, headers: { "Idempotency-Key": pending.current.key },
      });
      pending.current = null;
      onAssigned(data.data);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to assign this defect.");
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
      setStale(false);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to reload this defect.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form id={`assignment-${projectId}-${defect.id}`} onSubmit={submit} aria-label={reassign ? "Reassign contractor" : "Assign contractor"}
      className="mt-4 grid gap-3 border-t border-slate-200 pt-4">
      <label className="text-sm font-semibold">Contractor
        <select required value={contractorId} disabled={busy || stale || contractors === null}
          onChange={(event) => setContractorId(event.target.value)}
          className="mt-1 block w-full rounded border p-2 font-normal">
          <option value="">{contractors === null ? "Loading…" : "Select a contractor"}</option>
          {contractors?.map((c) => (
            <option key={c.user_id} value={c.user_id}>{c.full_name} ({c.email})</option>
          ))}
        </select>
      </label>
      {contractors?.length === 0 && <p className="text-sm text-slate-600">This project has no active contractors yet.</p>}
      <label className="text-sm font-semibold">Due date (UTC)
        <input type="date" required min={minimum} value={dueDate} disabled={busy || stale}
          onChange={(event) => setDueDate(event.target.value)}
          className="mt-1 block w-full rounded border p-2 font-normal" />
      </label>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {options.error && <p role="alert" className="text-red-700">{options.error}</p>}
      <div className="flex flex-wrap gap-4">
        {stale && <button type="button" disabled={busy} onClick={reload} className="underline">Reload latest defect</button>}
        <button disabled={busy || stale || !csrfToken || !contractorId || !dueDate}
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
          {reassign ? "Reassign" : "Assign"}
        </button>
      </div>
    </form>
  );
}
