
"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";

import { useAuth } from "../../contexts/auth-context";
import { ApiError } from "../../lib/api";

export default function LoginPage() {
  const router = useRouter();

  const {
    login,
    isAuthenticated,
    isLoading,
    sessionError,
  } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!isLoading && isAuthenticated) {
      router.replace("/dashboard");
    }
  }, [isAuthenticated, isLoading, router]);

  async function handleSubmit(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (isLoading || isSubmitting) {
      return;
    }

    setError("");

    if (!email.trim() || !password) {
      setError("Please enter your email and password.");
      return;
    }

    setIsSubmitting(true);

    try {
      await login({
        email: email.trim(),
        password,
      });

      router.replace("/dashboard");
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 401) {
          setError("Invalid email or password.");
        } else if (error.status === 429) {
          setError(
            "Too many login attempts. Please try again later.",
          );
        } else if (error.status === 422) {
          setError("Please enter valid login credentials.");
        } else {
          setError("Unable to sign in. Please try again.");
        }
      } else {
        setError(
          "Unable to connect to the server. Please try again.",
        );
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <main className="min-h-screen bg-slate-50 text-slate-900 lg:grid lg:grid-cols-2">

      {/* Branding section */}
      <section className="hidden flex-col justify-between bg-slate-950 p-12 text-white lg:flex xl:p-16">

        <div className="flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-amber-400 text-xl font-bold text-slate-950">
            SD
          </div>

          <span className="text-2xl font-bold">
            SiteDiary AI
          </span>
        </div>

        <div className="max-w-xl">
          <p className="mb-5 text-sm font-semibold uppercase tracking-widest text-amber-400">
            Construction Management
          </p>

          <h1 className="text-5xl font-bold leading-tight">
            Smarter inspections.
            <br />
            Better construction.
          </h1>

          <p className="mt-6 text-lg leading-relaxed text-slate-400">
            Manage construction defects, coordinate repairs,
            verify completed work, and maintain a reliable
            inspection history in one centralized platform.
          </p>

          <div className="mt-10 space-y-5">
            {[
              "Defect inspection and registration",
              "Contractor assignment and repair tracking",
              "Independent verification and reporting",
            ].map((feature) => (
              <div
                key={feature}
                className="flex items-center gap-3"
              >
                <span
                  aria-hidden="true"
                  className="flex h-7 w-7 items-center justify-center rounded-full bg-amber-400/15 text-amber-400"
                >
                  ✓
                </span>

                <span className="text-slate-200">
                  {feature}
                </span>
              </div>
            ))}
          </div>
        </div>

        <p className="text-sm text-slate-400">
          SiteDiary AI — Defect Inspection &amp; Reporting
        </p>
      </section>

      {/* Authentication section */}
      <section className="flex min-h-screen items-center justify-center px-6 py-12 sm:px-12">

        <div className="w-full max-w-md">

          <div className="mb-10 flex items-center gap-3 lg:hidden">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-amber-400 font-bold text-slate-950">
              SD
            </div>

            <span className="text-xl font-bold">
              SiteDiary AI
            </span>
          </div>

          <div className="mb-8">
            <p className="mb-2 text-sm font-semibold uppercase tracking-wider text-slate-500">
              Secure workspace
            </p>

            <h2 className="text-3xl font-bold tracking-tight">
              Welcome back
            </h2>

            <p className="mt-3 text-slate-600">
              Sign in to access your SiteDiary AI workspace.
            </p>
          </div>

          <form
            onSubmit={handleSubmit}
            className="space-y-6"
          >

            {(error || sessionError) && (
              <div
                role="alert"
                className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700"
              >
                {error || sessionError}
              </div>
            )}

            <div>
              <label
                htmlFor="email"
                className="mb-2 block text-sm font-semibold"
              >
                Email address
              </label>

              <input
                id="email"
                name="email"
                type="email"
                autoComplete="username"
                placeholder="you@company.com"
                value={email}
                onChange={(event) =>
                  setEmail(event.target.value)
                }
                required
                disabled={isLoading || isSubmitting}
                className="w-full rounded-lg border border-slate-300 bg-white px-4 py-3 outline-none transition focus:border-amber-500 focus:ring-2 focus:ring-amber-400/30 disabled:opacity-60"
              />
            </div>

            <div>
              <label
                htmlFor="password"
                className="mb-2 block text-sm font-semibold"
              >
                Password
              </label>

              <div className="relative">
                <input
                  id="password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  placeholder="Enter your password"
                  value={password}
                  onChange={(event) =>
                    setPassword(event.target.value)
                  }
                  required
                  disabled={isLoading || isSubmitting}
                  className="w-full rounded-lg border border-slate-300 bg-white py-3 pl-4 pr-20 outline-none transition focus:border-amber-500 focus:ring-2 focus:ring-amber-400/30 disabled:opacity-60"
                />

                <button
                  type="button"
                  aria-label={
                    showPassword
                      ? "Hide password"
                      : "Show password"
                  }
                  onClick={() =>
                    setShowPassword(!showPassword)
                  }
                  className="absolute inset-y-0 right-4 text-sm font-medium text-slate-500 hover:text-slate-900"
                >
                  {showPassword ? "Hide" : "Show"}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={
                isLoading ||
                isSubmitting ||
                isAuthenticated
              }
              className="w-full rounded-lg bg-slate-950 px-4 py-3.5 font-semibold text-white transition hover:bg-slate-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-950 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isSubmitting
                ? "Signing in..."
                : isLoading
                  ? "Checking session..."
                  : isAuthenticated
                    ? "Redirecting..."
                    : "Sign in"}
            </button>
          </form>

          <div className="mt-8 border-t border-slate-200 pt-6 text-center">
            <p className="text-sm text-slate-500">
              Authorized personnel only.
            </p>

            <p className="mt-2 text-xs text-slate-500">
              Contact your administrator for account access.
            </p>
          </div>
        </div>
      </section>
    </main>
  );
}
