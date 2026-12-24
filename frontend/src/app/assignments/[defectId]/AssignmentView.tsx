"use client";

import Link from "next/link";

import { useCallback, useState, type ReactNode } from "react";

import { useAssignmentData } from "../use-assignment-data";
import { HistoryTimeline } from "../../../components/defect-history";
import InspectionPhotos from "../../../components/inspection-photos";
import RepairSubmission from "../../../components/repair-submission";
import WorkspaceLayout from "../../../components/workspace-layout";
import { useAuth } from "../../../contexts/auth-context";
import { ApiError } from "../../../lib/api";
import {
  formatDueDate,
  getAssignedDefect,
  isOverdue,
  statusLabel,
} from "../../../lib/assigned-defects";

function Field({ label, wide, children }: { label: string; wide?: boolean; children: ReactNode }) {
  return (
    <div className={wide ? "sm:col-span-2" : undefined}>
      <dt className="text-xs font-semibold uppercase tracking-wider text-slate-500">{label}</dt>
      <dd className="mt-1 text-sm text-slate-900">{children}</dd>
    </div>
  );
}

export default function AssignmentView({ defectId }: { defectId: string }) {
  const load = useCallback((signal: AbortSignal) => getAssignedDefect(defectId, signal), [defectId]);
  const { user } = useAuth();
  const [submitted, setSubmitted] = useState<string>();
  const { data, error, retry, refreshing, clear } = useAssignmentData(load, true);
  const defect = data?.assignment_id && data.contractor_id === user?.id && data.defect_id === defectId ? data : undefined;
  const blocked = refreshing || !!error;
  const success = submitted && submitted === defect?.assignment_id && defect?.status === "Repair submitted";
  const missing = error instanceof ApiError && [403, 404, 422].includes(error.status);

  return (
    <WorkspaceLayout title={defect?.reference_code ?? "Assigned defect"} description="Defect assigned to you for repair">
      <Link href="/assignments" className="inline-flex min-h-11 items-center text-sm font-semibold text-amber-700 hover:underline">
        ← Back to my assignments
      </Link>

      {success && <p role="status" className="text-green-800">Repair submitted successfully.</p>}
      {refreshing && <p role="status">Loading latest defect…</p>}
      {missing || (data && !defect) ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
          <h2 className="text-lg font-bold">Record unavailable</h2>
          <p className="mt-2 text-sm text-slate-500">This defect is not assigned to you, or it was reassigned to another contractor.</p>
        </div>
      ) : error && !refreshing ? (
        <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          {error.message}{" "}
          <button type="button" className="underline" onClick={retry}>Retry</button>
        </p>
      ) : null}
      {defect && (
        <article key={defect.assignment_id} className={blocked ? "hidden" : "grid gap-6 [overflow-wrap:anywhere]"}>
          {defect.needs_action && (
            <section className="rounded-xl border border-amber-300 bg-amber-50 p-4">
              <h2 className="font-bold text-amber-900">{defect.action_label}</h2>
              <p className="mt-1 text-sm text-amber-900">
                {defect.status === "Rejected"
                  ? "The engineer rejected your last repair. Fix the issue and submit new after-repair photos."
                  : "Repair this defect and submit after-repair photos for the engineer to review."}
              </p>
            </section>
          )}

          {defect.needs_action && (
            <RepairSubmission defectId={defect.defect_id} version={defect.version} blocked={blocked}
              onReload={retry} onDenied={clear}
              onSubmitted={() => { setSubmitted(defect.assignment_id); clear(); }} />
          )}
          <dl className="grid gap-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm sm:grid-cols-2">
            <Field label="Description" wide>{defect.description}</Field>
            <Field label="Status">{statusLabel(defect.status)}</Field>
            {!defect.needs_action && <Field label="Progress">{defect.action_label}</Field>}
            <Field label="Category">{defect.category ?? "—"}</Field>
            <Field label="Project">{defect.project.name}</Field>
            <Field label="Site area">{defect.area.label}</Field>
            <Field label="Due date">
              <span className={isOverdue(defect) ? "font-semibold text-red-700" : undefined}>
                {formatDueDate(defect.due_date)}{isOverdue(defect) && " (overdue)"}
              </span>
            </Field>
            <Field label="Assigned on">{new Date(defect.assigned_at).toLocaleString()}</Field>
          </dl>

          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <InspectionPhotos
              path={`/projects/${defect.project.id}/defects/${defect.defect_id}/photos`}
              reference={defect.reference_code}
            />
          </div>

          <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="mb-3 font-bold">History</h2>
            <HistoryTimeline events={defect.history} />
          </section>
        </article>
      )}
    </WorkspaceLayout>
  );
}
