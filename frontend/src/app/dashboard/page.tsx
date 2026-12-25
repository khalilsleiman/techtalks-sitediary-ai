"use client";

import Link from "next/link";

import WorkspaceLayout from "../../components/workspace-layout";
import { useAuth } from "../../contexts/auth-context";

export default function DashboardPage() {
  const { user } = useAuth();

  return (
    <WorkspaceLayout
      title="Dashboard"
      description="Construction inspection workspace"
    >
      {user && (
        <>
          {/* Welcome card */}
          <div className="rounded-xl bg-slate-950 p-8 text-white">
            <p className="text-xs font-semibold uppercase tracking-widest text-amber-400">
              Your workspace
            </p>

            <h2 className="mt-3 text-3xl font-bold">
              Welcome, {user.full_name}
            </h2>

            <p className="mt-3 max-w-xl text-sm leading-relaxed text-slate-400">
              Manage construction inspections, coordinate
              repairs, and maintain reliable defect records
              with SiteDiary AI.
            </p>
          </div>

          {/* Account information */}
          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="text-lg font-bold">
              Account information
            </h2>

            <p className="mt-1 text-sm text-slate-500">
              Your authenticated account details.
            </p>

            <dl className="mt-6 grid gap-6 sm:grid-cols-2">
              <div>
                <dt className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Full name
                </dt>

                <dd className="mt-2 font-medium">
                  {user.full_name}
                </dd>
              </div>

              <div>
                <dt className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Email address
                </dt>

                <dd className="mt-2 break-all font-medium">
                  {user.email}
                </dd>
              </div>

              <div>
                <dt className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Account status
                </dt>

                <dd
                  className={`mt-2 font-medium ${
                    user.is_active
                      ? "text-emerald-700"
                      : "text-red-700"
                  }`}
                >
                  {user.is_active ? "Active" : "Inactive"}
                </dd>
              </div>

              <div>
                <dt className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Authentication
                </dt>

                <dd className="mt-2 font-medium">
                  Session-based
                </dd>
              </div>
            </dl>
          </div>

          {/* Project workspace */}
          <div className="rounded-xl border border-slate-200 bg-white p-8 text-center shadow-sm">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-xl bg-amber-50 text-2xl font-bold text-amber-600">
              P
            </div>

            <h2 className="mt-4 text-lg font-bold">
              Project workspace
            </h2>

            <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-slate-500">
              Open a project to view defects and repair evidence.
              Engineers can review repairs and download PDF reports.
              Contractors can submit repairs from My assignments.
            </p>

            <Link
              href="/projects"
              className="mt-6 inline-flex items-center justify-center gap-2 rounded-lg bg-amber-400 px-6 py-3 text-sm font-semibold text-slate-950 transition hover:bg-amber-500"
            >
              View projects

              <svg
                aria-hidden="true"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="h-4 w-4"
              >
                <path d="M5 12h14M12 5l7 7-7 7" />
              </svg>
            </Link>
          </div>
        </>
      )}
    </WorkspaceLayout>
  );
}
