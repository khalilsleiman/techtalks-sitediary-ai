"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { useAuth } from "../contexts/auth-context";

type WorkspaceLayoutProps = {
  title: string;
  description: string;
  children: ReactNode;
};

const navigationItems = [
  {
    label: "Dashboard",
    href: "/dashboard",
  },
  {
    label: "Projects",
    href: "/projects",
  },
  {
    label: "My assignments",
    href: "/assignments",
  },
];

const upcomingItems = [
  "Defects",
  "Repair Tracking",
  "Reports",
];

export default function WorkspaceLayout({
  title,
  description,
  children,
}: WorkspaceLayoutProps) {
  const router = useRouter();
  const pathname = usePathname();

  const {
    user,
    isAuthenticated,
    isLoading,
    sessionError,
    logout,
  } = useAuth();

  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [isMenuOpen, setIsMenuOpen] = useState(false);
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

  function isActiveRoute(href: string) {
    return (
      pathname === href ||
      pathname.startsWith(`${href}/`)
    );
  }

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
            type="button"
            onClick={() => window.location.reload()}
            className="mt-6 w-full rounded-lg bg-slate-950 px-4 py-3 font-semibold text-white"
          >
            Try again
          </button>
        </div>
      </main>
    );
  }

  if (!isAuthenticated || !user) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-900">
        <p role="status">
          Redirecting to sign in...
        </p>
      </main>
    );
  }

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900 md:flex">

      {/* Shared workspace sidebar */}
      <aside className="flex flex-col bg-slate-950 p-5 text-white md:min-h-screen md:w-64 md:shrink-0 md:p-6">

        <div className="flex items-center justify-between gap-3">

          <Link
            href="/dashboard"
            className="flex min-w-0 items-center gap-3"
            onClick={() => setIsMenuOpen(false)}
          >
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-amber-400 font-bold text-slate-950">
              SD
            </div>

            <div className="min-w-0">
              <p className="text-lg font-bold">
                SiteDiary AI
              </p>

              <p className="text-xs text-slate-400">
                Inspection workspace
              </p>
            </div>
          </Link>

          {/* Mobile navigation toggle */}
          <button
            type="button"
            aria-label={
              isMenuOpen
                ? "Close navigation"
                : "Open navigation"
            }
            aria-expanded={isMenuOpen}
            aria-controls="workspace-navigation"
            onClick={() => setIsMenuOpen((current) => !current)}
            className="rounded-lg border border-slate-700 p-2 text-white transition hover:bg-slate-800 md:hidden"
          >
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              className="h-6 w-6"
            >
              {isMenuOpen ? (
                <path d="M6 6l12 12M18 6L6 18" />
              ) : (
                <path d="M4 6h16M4 12h16M4 18h16" />
              )}
            </svg>
          </button>

        </div>

        <div
          id="workspace-navigation"
          className={`flex-1 flex-col ${
            isMenuOpen ? "flex" : "hidden"
          } md:flex`}
        >

          <nav
            aria-label="Main navigation"
            className="mt-8 space-y-2 md:mt-10"
          >
            <p className="mb-4 text-xs font-semibold uppercase tracking-widest text-slate-500">
              Workspace
            </p>

            {navigationItems.map((item) => {
              const active = isActiveRoute(item.href);

              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  onClick={() => setIsMenuOpen(false)}
                  className={`block rounded-lg px-4 py-3 text-sm font-semibold transition ${
                    active
                      ? "bg-amber-400 text-slate-950"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}

            {upcomingItems.map((item) => (
              <div
                key={item}
                aria-disabled="true"
                className="flex items-center justify-between rounded-lg px-4 py-3 text-sm text-slate-400"
              >
                <span>{item}</span>

                <span className="text-xs text-slate-500">
                  Soon
                </span>
              </div>
            ))}
          </nav>

          {/* Account and logout */}
          <div className="mt-auto pt-8 md:pt-10">
            <div className="border-t border-slate-800 pt-5">
              <p className="truncate text-sm font-semibold">
                {user.full_name}
              </p>

              <p className="mt-1 truncate text-xs text-slate-400">
                {user.email}
              </p>

              <button
                type="button"
                onClick={handleLogout}
                disabled={isLoggingOut}
                className="mt-5 w-full rounded-lg border border-slate-700 px-4 py-3 text-sm font-medium transition hover:bg-slate-800 disabled:opacity-50"
              >
                {isLoggingOut
                  ? "Signing out..."
                  : "Sign out"}
              </button>
            </div>
          </div>

        </div>
      </aside>

      {/* Main workspace */}
      <main className="min-w-0 flex-1">

        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 bg-white px-5 py-5 md:px-8">

          <div>
            <h1 className="text-xl font-bold">
              {title}
            </h1>

            <p className="mt-1 text-sm text-slate-500">
              {description}
            </p>
          </div>

          <div className="flex items-center gap-2 rounded-full bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-700">
            <span className="h-2 w-2 rounded-full bg-emerald-500" />
            Authenticated
          </div>

        </header>

        <div className="space-y-6 p-5 md:p-8">

          {error && (
            <div
              role="alert"
              className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700"
            >
              {error}
            </div>
          )}

          {children}

        </div>
      </main>
    </div>
  );
}