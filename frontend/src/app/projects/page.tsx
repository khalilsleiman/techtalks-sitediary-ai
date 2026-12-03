"use client";

import Link from "next/link";
import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";

import WorkspaceLayout from "../../components/workspace-layout";
import { useAuth } from "../../contexts/auth-context";
import { ApiError } from "../../lib/api";
import {
  createProject,
  getProjects,
  type ProjectListItem,
  type ProjectStatus,
} from "../../lib/projects";

type StatusFilter = "all" | ProjectStatus;

type PendingRequest = {
  name: string;
  requestId: string;
};

const inputClassName =
  "w-full rounded-lg border border-slate-300 bg-white px-4 py-3 text-sm text-slate-900 outline-none transition focus:border-amber-500 focus:ring-2 focus:ring-amber-100 disabled:bg-slate-100";

function formatDate(value: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(new Date(value));
}

function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    switch (error.status) {
      case 401:
        return "Your session has expired. Please refresh and sign in again.";
      case 403:
        return "You do not have permission to perform this action.";
      case 409:
        return "A request conflict occurred. Please refresh your projects before trying again.";
      case 422:
        return "Invalid project information. Please check your input.";
      default:
        return error.message;
    }
  }

  return "Unable to connect to the server. Please try again.";
}

export default function ProjectsPage() {
  return (
    <WorkspaceLayout
      title="Projects"
      description="Manage construction projects and site areas"
    >
      <ProjectsContent />
    </WorkspaceLayout>
  );
}

function ProjectsContent() {
  const { user, csrfToken } = useAuth();

  const [projects, setProjects] = useState<ProjectListItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] =
    useState<StatusFilter>("all");

  const [isFormOpen, setIsFormOpen] = useState(false);
  const [projectName, setProjectName] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const [formError, setFormError] = useState("");
  const [successMessage, setSuccessMessage] = useState("");

  const pendingRequest = useRef<PendingRequest | null>(null);
  const submittingRef = useRef(false);

  const canCreateProjects =
    user?.can_create_projects === true;

  // Retrieve projects accessible to the authenticated user.
  useEffect(() => {
    const controller = new AbortController();

    getProjects(controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) {
          setProjects(data);
          setLoadError("");
        }
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setLoadError(getErrorMessage(error));

          if (error instanceof ApiError && error.status === 401) {
            setProjects([]);
          }
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      });

    return () => controller.abort();
  }, [refreshKey]);

  function refreshProjects() {
    setIsLoading(true);
    setLoadError("");
    setRefreshKey((current) => current + 1);
  }

  function openCreateForm() {
    setFormError("");
    setSuccessMessage("");
    setIsFormOpen(true);
  }

  function closeCreateForm() {
    if (submittingRef.current) {
      return;
    }

    setIsFormOpen(false);
    setFormError("");

    // Preserve the request ID and input if a previous
    // submission may have reached the server.
    if (!pendingRequest.current) {
      setProjectName("");
    }
  }

  async function handleCreateProject(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (submittingRef.current) {
      return;
    }

    setFormError("");
    setSuccessMessage("");

    if (!canCreateProjects) {
      setFormError("You do not have permission to create projects.");
      return;
    }

    if (!csrfToken) {
      setFormError(
        "Your session could not be verified. Please refresh the page.",
      );
      return;
    }

    const name = projectName.trim();

    if (!name || name.length > 200) {
      setFormError(
        "Project name must contain between 1 and 200 characters.",
      );
      return;
    }

    submittingRef.current = true;
    setIsSubmitting(true);

    try {
      // Reuse the same request ID when retrying
      // the same logical operation.
      if (
        !pendingRequest.current ||
        pendingRequest.current.name !== name
      ) {
        pendingRequest.current = {
          name,
          requestId: crypto.randomUUID(),
        };
      }

      const result = await createProject(
        { name },
        csrfToken,
        pendingRequest.current.requestId,
      );

      const newProject: ProjectListItem = {
        ...result.project,
        role: result.membership.role,
      };

      setProjects((current) => [
        newProject,
        ...current.filter(
          (project) => project.id !== newProject.id,
        ),
      ]);

      pendingRequest.current = null;

      setProjectName("");
      setIsFormOpen(false);
      setSearch("");
      setStatusFilter("all");

      setSuccessMessage(
        `Project "${newProject.name}" created successfully.`,
      );

      refreshProjects();
    } catch (error: unknown) {
      // A network or server error may occur after
      // the backend has committed the operation.
      // Preserve the request ID for a safe retry.
      if (
        error instanceof ApiError &&
        [400, 401, 403, 404, 422].includes(error.status)
      ) {
        pendingRequest.current = null;
      }

      setFormError(getErrorMessage(error));
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  }

  const activeCount = projects.filter(
    (project) => project.status === "active",
  ).length;

  const archivedCount = projects.filter(
    (project) => project.status === "archived",
  ).length;

  const filteredProjects = projects.filter((project) => {
    const matchesSearch = project.name
      .toLowerCase()
      .includes(search.trim().toLowerCase());

    const matchesStatus =
      statusFilter === "all" ||
      project.status === statusFilter;

    return matchesSearch && matchesStatus;
  });

  return (
    <>
      {/* Page introduction */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-widest text-amber-600">
            Project workspace
          </p>

          <h2 className="mt-2 text-2xl font-bold">
            Your construction projects
          </h2>

          <p className="mt-2 text-sm text-slate-500">
            Access your projects and organize construction
            locations for defect inspections.
          </p>
        </div>

        {canCreateProjects && !isFormOpen && (
          <button
            type="button"
            onClick={openCreateForm}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-amber-400 px-5 py-3 text-sm font-semibold text-slate-950 transition hover:bg-amber-500"
          >
            <span aria-hidden="true" className="text-lg">
              +
            </span>
            New Project
          </button>
        )}
      </div>

      {/* Success feedback */}
      {successMessage && (
        <div
          role="status"
          className="flex items-center justify-between gap-4 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800"
        >
          <span>{successMessage}</span>

          <button
            type="button"
            aria-label="Dismiss notification"
            onClick={() => setSuccessMessage("")}
            className="font-bold"
          >
            ×
          </button>
        </div>
      )}

      {/* Create project form */}
      {canCreateProjects && isFormOpen && (
        <div className="rounded-xl border border-amber-200 bg-white p-6 shadow-sm">
          <h3 className="text-lg font-bold">
            Create a new project
          </h3>

          <p className="mt-1 text-sm text-slate-500">
            You will automatically become an engineer
            member of this project.
          </p>

          <form
            onSubmit={handleCreateProject}
            className="mt-6 space-y-4"
          >
            <div>
              <label
                htmlFor="project-name"
                className="mb-2 block text-sm font-semibold"
              >
                Project name
                <span className="ml-1 text-red-500">*</span>
              </label>

              <input
                id="project-name"
                name="project-name"
                type="text"
                value={projectName}
                onChange={(event) =>
                  setProjectName(event.target.value)
                }
                placeholder="e.g. Residential Building A"
                required
                maxLength={200}
                disabled={isSubmitting}
                className={inputClassName}
              />

              <p className="mt-2 text-right text-xs text-slate-500">
                {projectName.length}/200 characters
              </p>
            </div>

            {formError && (
              <div
                role="alert"
                className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700"
              >
                {formError}
              </div>
            )}

            <div className="flex flex-wrap justify-end gap-3">
              <button
                type="button"
                onClick={closeCreateForm}
                disabled={isSubmitting}
                className="rounded-lg border border-slate-300 px-5 py-3 text-sm font-semibold transition hover:bg-slate-50 disabled:opacity-50"
              >
                Cancel
              </button>

              <button
                type="submit"
                disabled={
                  isSubmitting || !projectName.trim()
                }
                className="rounded-lg bg-slate-950 px-5 py-3 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {isSubmitting
                  ? "Creating project..."
                  : "Create Project"}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Project statistics */}
      <div className="grid gap-4 sm:grid-cols-3">
        {[
          {
            label: "Total projects",
            value: projects.length,
            color: "text-slate-900",
          },
          {
            label: "Active projects",
            value: activeCount,
            color: "text-emerald-700",
          },
          {
            label: "Archived projects",
            value: archivedCount,
            color: "text-slate-500",
          },
        ].map((item) => (
          <div
            key={item.label}
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <p className="text-sm font-medium text-slate-500">
              {item.label}
            </p>

            <p className={`mt-3 text-3xl font-bold ${item.color}`}>
              {isLoading || loadError ? "—" : item.value}
            </p>
          </div>
        ))}
      </div>

      {/* Search and filtering */}
      <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row">
        <div className="flex-1">
          <input
            type="search"
            aria-label="Search projects"
            placeholder="Search projects by name..."
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            className={inputClassName}
          />
        </div>

        <select
          aria-label="Filter projects by status"
          value={statusFilter}
          onChange={(event) =>
            setStatusFilter(event.target.value as StatusFilter)
          }
          className={`${inputClassName} sm:w-48`}
        >
          <option value="all">All statuses</option>
          <option value="active">Active</option>
          <option value="archived">Archived</option>
        </select>

        <button
          type="button"
          onClick={refreshProjects}
          disabled={isLoading || isSubmitting}
          className="rounded-lg border border-slate-300 px-5 py-3 text-sm font-semibold transition hover:bg-slate-50 disabled:opacity-50"
        >
          Refresh
        </button>
      </div>

      {/* Loading state */}
      {isLoading ? (
        <div
          role="status"
          className="rounded-xl border border-slate-200 bg-white p-12 text-center"
        >
          <div className="mx-auto h-9 w-9 animate-spin rounded-full border-4 border-slate-200 border-t-amber-500" />

          <p className="mt-4 text-sm text-slate-500">
            Loading projects...
          </p>
        </div>
      ) : loadError ? (
        /* Error state */
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-6"
        >
          <h3 className="font-bold text-red-800">
            Unable to load projects
          </h3>

          <p className="mt-2 text-sm text-red-700">
            {loadError}
          </p>

          <button
            type="button"
            onClick={refreshProjects}
            className="mt-4 rounded-lg bg-red-700 px-4 py-2 text-sm font-semibold text-white"
          >
            Try again
          </button>
        </div>
      ) : projects.length === 0 ? (
        /* Empty workspace */
        <div className="rounded-xl border border-slate-200 bg-white p-12 text-center shadow-sm">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-xl bg-amber-50 text-2xl font-bold text-amber-600">
            P
          </div>

          <h3 className="mt-4 text-lg font-bold">
            No projects yet
          </h3>

          <p className="mx-auto mt-2 max-w-md text-sm text-slate-500">
            {canCreateProjects
              ? "Create your first construction project to start organizing site areas."
              : "Projects will appear here when you are added as a project member."}
          </p>

          {canCreateProjects && !isFormOpen && (
            <button
              type="button"
              onClick={openCreateForm}
              className="mt-6 rounded-lg bg-amber-400 px-5 py-3 text-sm font-semibold text-slate-950 hover:bg-amber-500"
            >
              Create your first project
            </button>
          )}
        </div>
      ) : filteredProjects.length === 0 ? (
        /* Empty search results */
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
          <h3 className="font-bold">
            No matching projects
          </h3>

          <p className="mt-2 text-sm text-slate-500">
            Try changing your search or status filter.
          </p>

          <button
            type="button"
            onClick={() => {
              setSearch("");
              setStatusFilter("all");
            }}
            className="mt-4 text-sm font-semibold text-amber-700 hover:underline"
          >
            Clear filters
          </button>
        </div>
      ) : (
        /* Project cards */
        <section aria-label="Project list">
          <p className="mb-4 text-sm text-slate-500">
            Showing {filteredProjects.length} of{" "}
            {projects.length} projects
          </p>

          <div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-3">
            {filteredProjects.map((project) => (
              <article
                key={project.id}
                className="flex min-w-0 flex-col rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-amber-300 hover:shadow-md"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-amber-50 text-amber-600">
                    <svg
                      aria-hidden="true"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="1.8"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      className="h-6 w-6"
                    >
                      <path d="M3 21h18M6 21V5l12-2v18M9 8h1m4 0h1M9 12h1m4 0h1M9 16h1m4 0h1" />
                    </svg>
                  </div>

                  <span
                    className={`rounded-full px-3 py-1 text-xs font-semibold ${
                      project.status === "active"
                        ? "bg-emerald-50 text-emerald-700"
                        : "bg-slate-100 text-slate-600"
                    }`}
                  >
                    {project.status === "active"
                      ? "Active"
                      : "Archived"}
                  </span>
                </div>

                <h3 className="mt-4 break-words text-lg font-bold">
                  {project.name}
                </h3>

                <dl className="mt-5 space-y-3 text-sm">
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-slate-500">
                      Your role
                    </dt>

                    <dd className="font-semibold capitalize">
                      {project.role}
                    </dd>
                  </div>

                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-slate-500">
                      Created
                    </dt>

                    <dd className="font-medium">
                      {formatDate(project.created_at)}
                    </dd>
                  </div>
                </dl>

                <div className="mt-auto pt-5">
                  <Link
                    href={`/projects/${project.id}`}
                    className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3 text-sm font-semibold transition hover:border-amber-400 hover:bg-amber-50"
                  >
                    View project

                    <span
                      aria-hidden="true"
                      className="text-amber-600"
                    >
                      →
                    </span>
                  </Link>
                </div>
              </article>
            ))}
          </div>
        </section>
      )}
    </>
  );
}