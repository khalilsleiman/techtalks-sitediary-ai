
"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { useAuth } from "../../contexts/auth-context";

export default function DashboardPage() {
  const router = useRouter();

  const {
    user,
    isAuthenticated,
    isLoading,
    sessionError,
    logout,
  } = useAuth();

  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!isLoading && !isAuthenticated && !sessionError) {
      router.replace("/login");
    }
  }, [isLoading, isAuthenticated, sessionError, router]);

  async function handleLogout() {
    if (isLoggingOut) {
      return;
    }

    setIsLoggingOut(true);
    setError("");

    try {
      await logout();
      router.replace("/login");
    } catch {
      setError("Unable to sign out. Please try again.");
    } finally {
      setIsLoggingOut(false);
    }
  }

  // Wait until the backend validates the session.
  if (isLoading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-900">
        <div role="status" className="text-center">
          <div className="mx-auto mb-4 h-10 w-10 animate-spin rounded-full border-4 border-slate-200 border-t-amber-500" />

          <p className="font-medium">
            {isLoggingOut
              ? "Signing out..."
              : "Verifying your session..."}
          </p>
        </div>
      </main>
    );
  }

  // Handle backend connection or session verification errors.
  if (sessionError) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-50 p-6 text-slate-900">
        <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-8 text-center shadow-sm">
          <h1 className="text-xl font-bold">
            Unable to verify your session
          </h1>

          <p className="mt-3 text-sm text-slate-600">
            Please check your connection and try again.
          </p>

          <button
            onClick={() => window.location.reload()}
            className="mt-6 w-full rounded-lg bg-slate-950 px-4 py-3 font-semibold text-white"
          >
            Try again
          </button>
        </div>
      </main>
    );
  }

  // Never render dashboard content without authentication.
  if (!isAuthenticated || !user) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-900">
        <p role="status">Redirecting to sign in...</p>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-slate-100 text-slate-900 md:flex">

      {/* Sidebar */}
      <aside className="flex flex-col bg-slate-950 p-6 text-white md:min-h-screen md:w-64 md:shrink-0">

        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-amber-400 font-bold text-slate-950">
            SD
          </div>

          <div>
            <p className="text-lg font-bold">
              SiteDiary AI
            </p>

            <p className="text-xs text-slate-400">
              Inspection workspace
            </p>
          </div>
        </div>

        <nav
          aria-label="Main navigation"
          className="mt-10 space-y-2"
        >
          <p className="mb-4 text-xs font-semibold uppercase tracking-widest text-slate-500">
            Workspace
          </p>

          <div
            aria-current="page"
            className="rounded-lg bg-amber-400 px-4 py-3 text-sm font-semibold text-slate-950"
          >
            Dashboard
          </div>

          {[
            "Projects",
            "Defects",
            "Repair Tracking",
            "Reports",
          ].map((item) => (
            <div
              key={item}
              className="flex items-center justify-between rounded-lg px-4 py-3 text-sm text-slate-400"
            >
              <span>{item}</span>

              <span className="text-xs text-slate-500">
                Soon
              </span>
            </div>
          ))}
        </nav>

        <div className="mt-auto pt-10">
          <div className="border-t border-slate-800 pt-5">
            <p className="truncate text-sm font-semibold">
              {user.full_name}
            </p>

            <p className="mt-1 truncate text-xs text-slate-400">
              {user.email}
            </p>

            <button
              onClick={handleLogout}
              disabled={isLoggingOut}
              className="mt-5 w-full rounded-lg border border-slate-700 px-4 py-3 text-sm font-medium transition hover:bg-slate-800 disabled:opacity-50"
            >
              {isLoggingOut ? "Signing out..." : "Sign out"}
            </button>
          </div>
        </div>
      </aside>

      {/* Main workspace */}
      <section className="min-w-0 flex-1">

        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 bg-white px-6 py-5 md:px-8">
          <div>
            <h1 className="text-xl font-bold">
              Dashboard
            </h1>

            <p className="mt-1 text-sm text-slate-500">
              Construction inspection workspace
            </p>
          </div>

          <div className="flex items-center gap-2 rounded-full bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-700">
            <span className="h-2 w-2 rounded-full bg-emerald-500" />
            Authenticated
          </div>
        </header>

        <div className="space-y-6 p-6 md:p-8">

          {error && (
            <div
              role="alert"
              className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700"
            >
              {error}
            </div>
          )}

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

                <dd className="mt-2 font-medium text-emerald-700">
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

          {/* Project workspace placeholder */}
          <div className="rounded-xl border border-slate-200 bg-white p-8 text-center shadow-sm">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-xl bg-amber-50 text-2xl font-bold text-amber-600">
              P
            </div>

            <h2 className="mt-4 text-lg font-bold">
              Project workspace
            </h2>

            <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-slate-500">
              Project and site area management will become
              available once the project management module
              is implemented.
            </p>
          </div>

        </div>
      </section>
    </main>
  );
}
