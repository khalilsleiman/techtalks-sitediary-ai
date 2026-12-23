"use client";

import Link from "next/link";
import { useAssignmentData } from "./use-assignment-data";
import { useState } from "react";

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
  const { data: defects, error, retry } = useAssignmentData(getAssignedDefects);
  const [filter, setFilter] = useState<Filter>("all");
  const [projectId, setProjectId] = useState("");
  const projects = new Map(defects?.map(({ project }) => [project.id, project.name]));
  const selected = projects.has(projectId) ? projectId : "";
  const scoped = defects?.filter((d) => !selected || d.project.id === selected) ?? [];
  const visible = scoped.filter((d) => matches(d, filter));

  return (
    <WorkspaceLayout title="My assignments" description="Defects assigned to you for repair">
      {error ? (
        <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          {error.message}{" "}
          <button type="button" className="underline" onClick={retry}>Retry</button>
        </p>
      ) : !defects ? (
        <p role="status" className="text-sm text-slate-600">Loading your assigned defects…</p>
      ) : defects.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
          <h2 className="text-lg font-bold">No defects are assigned to you right now</h2>
          <p className="mt-2 text-sm text-slate-500">When an engineer assigns you a repair, it will appear here.</p>
        </div>
      ) : (
        <>
          <label className="grid gap-1 text-sm font-semibold sm:max-w-sm">
            Project
            <select value={selected} onChange={(e) => setProjectId(e.target.value)}
              className="min-h-11 min-w-0 rounded-lg border border-slate-300 bg-white px-3 font-normal">
              <option value="">All projects</option>
              {Array.from(projects, ([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select>
          </label>
          <nav aria-label="Filter defects" className="flex flex-wrap gap-2 pb-1">
            {filters.map((option) => (
              <button key={option.id} type="button" aria-pressed={option.id === filter}
                onClick={() => setFilter(option.id)}
                className={`min-h-11 shrink-0 rounded-full px-4 text-sm font-semibold ${
                  option.id === filter ? "bg-slate-900 text-white" : "border border-slate-300 bg-white text-slate-700"
                }`}>
                {option.label} <span className="opacity-70">{scoped.filter((d) => matches(d, option.id)).length}</span>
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
              <ul className="grid gap-3 [overflow-wrap:anywhere] lg:hidden">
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
              <div className="hidden overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm lg:block">
                <table className="min-w-full [overflow-wrap:anywhere] divide-y divide-slate-200 text-sm">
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
