"use client";

// Story 1 - Engineer form to assign or reassign a defect to a contractor.
// Use it on the engineer's defect page:
//   <AssignDefectForm defectId={d.id} projectId={d.project_id} status={d.status}
//                     version={d.version} onAssigned={(r) => refresh()} />

import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";

import { ApiRequestError, apiGet, apiPost, newIdempotencyKey } from "@/lib/assignments/api";
import { todayIso } from "@/lib/assignments/format";
import type { AssignDefectRequest, AssignmentResult, ContractorOption, DefectStatus } from "@/lib/assignments/types";

const ASSIGNABLE: DefectStatus[] = ["Approved", "Assigned", "Rejected"];

interface Props {
  defectId: string;
  projectId: string;
  status: DefectStatus;
  version: number;
  currentContractorId?: string | null;
  onAssigned?: (result: AssignmentResult) => void;
}

type FieldErrors = { contractor_id?: string; due_date?: string; form?: string };

export function AssignDefectForm({ defectId, projectId, status, version, currentContractorId, onAssigned }: Props) {
  const [contractors, setContractors] = useState<ContractorOption[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [contractorId, setContractorId] = useState<string>(currentContractorId ?? "");
  const [dueDate, setDueDate] = useState<string>("");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [submitting, setSubmitting] = useState(false);
  const [success, setSuccess] = useState<string | null>(null);

  // Reuse the same key if the user retries the same values after a network error,
  // so the backend never records the assignment twice.
  const keyRef = useRef<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    apiGet<ContractorOption[]>(`/projects/${encodeURIComponent(projectId)}/contractors`, controller.signal)
      .then(setContractors)
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setLoadError(err instanceof ApiRequestError ? err.message : "Could not load contractors.");
      });
    return () => controller.abort();
  }, [projectId]);

  if (!ASSIGNABLE.includes(status)) {
    return null; // Draft, Repair submitted and Closed defects cannot be (re)assigned.
  }

  const isReassign = status !== "Approved";

  function onContractorChange(e: ChangeEvent<HTMLSelectElement>) {
    keyRef.current = null;
    setContractorId(e.target.value);
    setErrors((prev) => ({ ...prev, contractor_id: undefined, form: undefined }));
  }

  function onDueDateChange(e: ChangeEvent<HTMLInputElement>) {
    keyRef.current = null;
    setDueDate(e.target.value);
    setErrors((prev) => ({ ...prev, due_date: undefined, form: undefined }));
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSuccess(null);

    const nextErrors: FieldErrors = {};
    if (!contractorId) nextErrors.contractor_id = "Choose a contractor.";
    if (!dueDate) nextErrors.due_date = "Choose a due date.";
    else if (dueDate < todayIso()) nextErrors.due_date = "The due date cannot be in the past.";
    if (nextErrors.contractor_id || nextErrors.due_date) {
      setErrors(nextErrors);
      return;
    }

    if (keyRef.current === null) keyRef.current = newIdempotencyKey();
    const body: AssignDefectRequest = { contractor_id: contractorId, due_date: dueDate, expected_version: version };

    setSubmitting(true);
    try {
      const result = await apiPost<AssignmentResult>(
        `/defects/${encodeURIComponent(defectId)}/assignment`,
        body,
        keyRef.current,
      );
      keyRef.current = null;
      const name = contractors?.find((c) => c.user_id === result.contractor_id)?.full_name ?? "the contractor";
      setSuccess(result.kind === "reassignment" ? `Reassigned to ${name}.` : `Assigned to ${name}.`);
      setErrors({});
      onAssigned?.(result);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        if (err.field === "contractor_id" || err.field === "due_date") {
          setErrors({ [err.field]: err.message });
        } else if (err.code === "VERSION_CONFLICT" || err.code === "INVALID_STATE") {
          keyRef.current = null;
          setErrors({ form: `${err.message} Refresh the page to see the latest status.` });
        } else {
          setErrors({ form: err.message });
        }
      } else {
        setErrors({ form: "Could not reach the server. Check your connection and try again." });
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4 rounded-lg border border-gray-200 bg-white p-4">
      <h2 className="text-lg font-semibold text-gray-900">{isReassign ? "Reassign contractor" : "Assign contractor"}</h2>

      {loadError && (
        <p role="alert" className="text-sm text-red-700">
          {loadError}
        </p>
      )}

      <div>
        <label htmlFor="assign-contractor" className="block text-sm font-medium text-gray-800">
          Contractor
        </label>
        <select
          id="assign-contractor"
          value={contractorId}
          onChange={onContractorChange}
          disabled={contractors === null || submitting}
          aria-invalid={Boolean(errors.contractor_id)}
          aria-describedby={errors.contractor_id ? "assign-contractor-error" : undefined}
          className="mt-1 block min-h-11 w-full rounded-md border border-gray-300 bg-white px-3 text-sm focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-500"
        >
          <option value="">{contractors === null ? "Loading…" : "Select a contractor"}</option>
          {contractors?.map((c) => (
            <option key={c.user_id} value={c.user_id}>
              {c.full_name} ({c.email})
            </option>
          ))}
        </select>
        {contractors !== null && contractors.length === 0 && (
          <p className="mt-1 text-sm text-gray-600">This project has no active contractors yet.</p>
        )}
        {errors.contractor_id && (
          <p id="assign-contractor-error" className="mt-1 text-sm text-red-700">
            {errors.contractor_id}
          </p>
        )}
      </div>

      <div>
        <label htmlFor="assign-due-date" className="block text-sm font-medium text-gray-800">
          Due date
        </label>
        <input
          id="assign-due-date"
          type="date"
          min={todayIso()}
          value={dueDate}
          onChange={onDueDateChange}
          disabled={submitting}
          aria-invalid={Boolean(errors.due_date)}
          aria-describedby={errors.due_date ? "assign-due-date-error" : undefined}
          className="mt-1 block min-h-11 w-full rounded-md border border-gray-300 px-3 text-sm focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-500"
        />
        {errors.due_date && (
          <p id="assign-due-date-error" className="mt-1 text-sm text-red-700">
            {errors.due_date}
          </p>
        )}
      </div>

      {errors.form && (
        <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">
          {errors.form}
        </p>
      )}
      {success && (
        <p role="status" className="rounded-md bg-green-50 p-3 text-sm text-green-800">
          {success}
        </p>
      )}

      <button
        type="submit"
        disabled={submitting || contractors === null}
        className="inline-flex min-h-11 w-full items-center justify-center rounded-md bg-sky-700 px-4 font-medium text-white hover:bg-sky-800 disabled:cursor-not-allowed disabled:opacity-60 sm:w-auto"
      >
        {submitting ? "Saving…" : isReassign ? "Reassign" : "Assign"}
      </button>
    </form>
  );
}
