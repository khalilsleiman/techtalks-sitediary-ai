"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import InspectionPhotos from "../../../components/inspection-photos";
import WorkspaceLayout from "../../../components/workspace-layout";
import { ApiError } from "../../../lib/api";
import {
  formatDueDate,
  getAssignedDefect,
  isOverdue,
  statusLabel,
  type AssignedDefectDetail,
} from "../../../lib/assigned-defects";

function Field({ label, wide, children }: { label: string; wide?: boolean; children: ReactNode }) {
  return (
    <div className={wide ? "sm:col-span-2" : undefined}>
      <dt className="text-xs font-semibold uppercase tracking-wider text-slate-500">{label}</dt>
      <dd className="mt-1 text-sm text-slate-900">{children}</dd>
    </div>
  );
}

export default function AssignedDefectPage() {
  const { defectId } = useParams<{ defectId: string }>();
  const [defect, setDefect] = useState<AssignedDefectDetail | null>(null);
  const [error, setError] = useState("");
  const [missing, setMissing] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    getAssignedDefect(defectId, controller.signal)
      .then((data) => { if (!controller.signal.aborted) setDefect(data); })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;
        if (reason instanceof ApiError && (reason.status === 404 || reason.status === 422)) {
          setMissing(true);
        } else {
          setError(reason instanceof Error ? reason.message : "Unable to load this defect.");
        }
      });
    return () => controller.abort();
  }, [defectId, attempt]);

  return (
    <WorkspaceLayout title={defect?.reference_code ?? "Assigned defect"} description="Defect assigned to you for repair">
      <Link href="/assignments" className="inline-flex min-h-11 items-center text-sm font-semibold text-amber-700 hover:underline">
        ← Back to my assignments
      </Link>

      {missing ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center">
          <h2 className="text-lg font-bold">Record unavailable</h2>
          <p className="mt-2 text-sm text-slate-500">This defect is not assigned to you, or it was reassigned to another contractor.</p>
        </div>
      ) : error ? (
        <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          {error}{" "}
          <button type="button" className="underline" onClick={() => { setError(""); setAttempt((n) => n + 1); }}>Retry</button>
        </p>
      ) : defect === null ? (
        <p role="status" className="text-sm text-slate-600">Loading defect…</p>
      ) : (
        <article className="grid gap-6">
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

          <dl className="grid gap-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm sm:grid-cols-2">
            <Field label="Description" wide>{defect.description}</Field>
            <Field label="Status">{statusLabel(defect.status)}</Field>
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
            <ol className="grid gap-2 border-l-2 border-slate-200 pl-4">
              {defect.history.map((entry) => (
                <li key={entry.sequence_no} className="text-sm">
                  <span className="font-semibold">
                    {entry.previous_status
                      ? `${statusLabel(entry.previous_status)} → ${statusLabel(entry.new_status)}`
                      : statusLabel(entry.new_status)}
                  </span>
                  <span className="text-slate-500"> · {entry.actor_name} · {new Date(entry.changed_at).toLocaleString()}</span>
                </li>
              ))}
            </ol>
          </section>
        </article>
      )}
    </WorkspaceLayout>
  );
}
