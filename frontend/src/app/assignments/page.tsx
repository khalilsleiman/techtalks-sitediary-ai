"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import WorkspaceLayout from "../../components/workspace-layout";
import {
  formatDueDate,
  getAssignedDefects,
  isOverdue,
  statusLabel,
  type AssignedDefect,
} from "../../lib/assigned-defects";

type Filter = "all" | "action" | "review" | "closed";

const filters: { id: Filter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "action", label: "Needs action" },
  { id: "review", label: "Waiting review" },
  { id: "closed", label: "Closed" },
];

function matches(defect: AssignedDefect, filter: Filter): boolean {
  if (filter === "action") return defect.needs_action;
  if (filter === "review") return defect.status === "Repair submitted";
  if (filter === "closed") return defect.status === "Closed";
  return true;
}

function DueDate({ defect }: { defect: AssignedDefect }) {
  const overdue = isOverdue(defect);
  return (
    <span className={overdue ? "font-semibold text-red-700" : "text-slate-700"}>
      {formatDueDate(defect.due_date)}{overdue && " (overdue)"}
    </span>
  );
}

function StatusPill({ defect }: { defect: AssignedDefect }) {
  return (
    <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${
      defect.needs_action ? "bg-amber-100 text-amber-900" : "bg-slate-100 text-slate-700"
    }`}>
      {statusLabel(defect.status)}
    </span>
  );
}

export default function AssignmentsPage() {
  const [defects, setDefects] = useState<AssignedDefect[] | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [filter, setFilter] = useState<Filter>("all");

  useEffect(() => {
    const controller = new AbortController();
    getAssignedDefects(controller.signal)
      .then((data) => { if (!controller.signal.aborted) setDefects(data); })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) {
          setError(reason instanceof Error ? reason.message : "Unable to load your assigned defects.");
        }
      });
    return () => controller.abort();
  }, [attempt]);

  const visible = defects?.filter((defect) => matches(defect, filter)) ?? [];

  return (
    <WorkspaceLayout title="My assignments" description="Defects assigned to you for repair">
      {error ? (
        <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          {error}{" "}
          <button type="button" className="underline" onClick={() => {
            setError(""); setDefects(null); setAttempt((previous) => previous + 1);
          }}>Retry</button>
        </p>
      ) : defects === null ? (
        <p role="status" className="text-sm text-slate-600">Loading your assigned defects…</p>
      ) : defects.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
          <h2 className="text-lg font-bold">No defects are assigned to you right now</h2>
          <p className="mt-2 text-sm text-slate-500">When an engineer assigns you a repair, it will appear here.</p>
        </div>
      ) : (
        <>
          <nav aria-label="Filter defects" className="flex gap-2 overflow-x-auto pb-1">
            {filters.map((option) => (
              <button key={option.id} type="button" aria-pressed={option.id === filter}
                onClick={() => setFilter(option.id)}
                className={`min-h-11 shrink-0 rounded-full px-4 text-sm font-semibold ${
                  option.id === filter ? "bg-slate-900 text-white" : "border border-slate-300 bg-white text-slate-700"
                }`}>
                {option.label} <span className="opacity-70">{defects.filter((d) => matches(d, option.id)).length}</span>
              </button>
            ))}
          </nav>

          {visible.length === 0 ? (
            <p className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-600">
              {filter === "action" ? "Nothing needs your action right now." : "No defects in this view."}
            </p>
          ) : (
            <>
              {/* Mobile: cards */}
              <ul className="grid gap-3 md:hidden">
                {visible.map((defect) => (
                  <li key={defect.defect_id}>
                    <Link href={`/assignments/${defect.defect_id}`}
                      className={`block rounded-xl border bg-white p-4 shadow-sm ${defect.needs_action ? "border-amber-300" : "border-slate-200"}`}>
                      <div className="flex items-start justify-between gap-3">
                        <span className="font-mono text-sm font-semibold">{defect.reference_code}</span>
                        <StatusPill defect={defect} />
                      </div>
                      <p className="mt-2 line-clamp-2 text-sm text-slate-800">{defect.description}</p>
                      <p className="mt-2 text-xs text-slate-500">{defect.project.name} · {defect.area.label}</p>
                      <div className="mt-3 flex items-center justify-between text-sm">
                        <span className={defect.needs_action ? "font-semibold text-amber-800" : "text-slate-600"}>
                          {defect.action_label}
                        </span>
                        <span className="text-xs">Due <DueDate defect={defect} /></span>
                      </div>
                    </Link>
                  </li>
                ))}
              </ul>

              {/* Desktop: table */}
              <div className="hidden overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm md:block">
                <table className="min-w-full divide-y divide-slate-200 text-sm">
                  <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wider text-slate-500">
                    <tr>
                      <th scope="col" className="px-4 py-3">Reference</th>
                      <th scope="col" className="px-4 py-3">Description</th>
                      <th scope="col" className="px-4 py-3">Project / area</th>
                      <th scope="col" className="px-4 py-3">Due</th>
                      <th scope="col" className="px-4 py-3">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {visible.map((defect) => (
                      <tr key={defect.defect_id} className="hover:bg-slate-50">
                        <td className="whitespace-nowrap px-4 py-3">
                          <Link href={`/assignments/${defect.defect_id}`} className="font-mono font-semibold text-amber-700 hover:underline">
                            {defect.reference_code}
                          </Link>
                        </td>
                        <td className="max-w-sm px-4 py-3"><p className="line-clamp-2">{defect.description}</p></td>
                        <td className="px-4 py-3">
                          <p className="font-medium">{defect.project.name}</p>
                          <p className="text-xs text-slate-500">{defect.area.label}</p>
                        </td>
                        <td className="whitespace-nowrap px-4 py-3"><DueDate defect={defect} /></td>
                        <td className="px-4 py-3">
                          <div className="flex flex-col items-start gap-1">
                            <StatusPill defect={defect} />
                            <span className={`text-xs ${defect.needs_action ? "font-semibold text-amber-800" : "text-slate-500"}`}>
                              {defect.action_label}
                            </span>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </>
      )}
    </WorkspaceLayout>
  );
}
