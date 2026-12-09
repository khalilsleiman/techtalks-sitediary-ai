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
  defect: { id: string; status: string; version: number };
  csrfToken: string | null;
  onAssigned: (result: AssignmentResult) => void;
  onReload: () => Promise<void>;
};

const ASSIGNABLE = ["Approved", "Assigned", "Rejected"];

function today(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

export default function DefectAssignment({ projectId, defect, csrfToken, onAssigned, onReload }: Props) {
  const [contractors, setContractors] = useState<Contractor[] | null>(null);
  const [contractorId, setContractorId] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [error, setError] = useState("");
  const [done, setDone] = useState("");
  const [stale, setStale] = useState(false);
  const [busy, setBusy] = useState(false);
  const pending = useRef<{ body: string; key: string } | null>(null);
  const submitting = useRef(false);

  useEffect(() => {
    let active = true;
    apiRequest<Contractor[]>(`/projects/${projectId}/contractors`)
      .then(({ data }) => { if (active) setContractors(data); })
      .catch((reason) => {
        if (active) setError(reason instanceof Error ? reason.message : "Unable to load contractors.");
      });
    return () => { active = false; };
  }, [projectId]);

  if (!ASSIGNABLE.includes(defect.status)) return null;
  const reassign = defect.status !== "Approved";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current || !csrfToken || stale || !contractorId || !dueDate) return;
    if (dueDate < today()) {
      setError("The due date cannot be in the past.");
      return;
    }
    const body = JSON.stringify({ contractor_id: contractorId, due_date: dueDate, expected_version: defect.version });
    // Same key for a retry of the same request, so it is never recorded twice.
    if (pending.current?.body !== body) pending.current = { body, key: crypto.randomUUID() };
    submitting.current = true;
    setBusy(true);
    setError("");
    setDone("");
    try {
      const { data } = await apiRequest<{ data: AssignmentResult }>(`/defects/${defect.id}/assignment`, {
        method: "POST", csrfToken, body, headers: { "Idempotency-Key": pending.current.key },
      });
      const name = contractors?.find((c) => c.user_id === data.data.contractor_id)?.full_name ?? "the contractor";
      setDone(data.data.kind === "reassignment" ? `Reassigned to ${name}.` : `Assigned to ${name}.`);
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
    <form onSubmit={submit} aria-label={reassign ? "Reassign contractor" : "Assign contractor"}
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
      <label className="text-sm font-semibold">Due date
        <input type="date" required min={today()} value={dueDate} disabled={busy || stale}
          onChange={(event) => setDueDate(event.target.value)}
          className="mt-1 block w-full rounded border p-2 font-normal" />
      </label>
      {error && <p role="alert" className="text-red-700">{error}</p>}
      {done && <p role="status" className="text-green-700">{done}</p>}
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
