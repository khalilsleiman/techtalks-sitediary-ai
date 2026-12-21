"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import {
  Suspense,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";

import ProjectMembers from "../../../components/project-members";
import ProjectDefects from "../../../components/project-defects";
import WorkspaceLayout from "../../../components/workspace-layout";
import { useAuth } from "../../../contexts/auth-context";
import { ApiError } from "../../../lib/api";
import {
  createSiteArea,
  getProjects,
  getSiteAreas,
  type ProjectListItem,
  type SiteArea,
  type SiteAreaCreate,
} from "../../../lib/projects";

type AreaForm = {
  building: string;
  floor: string;
  room: string;
  grid_line: string;
};

type PendingRequest = {
  payload: string;
  requestId: string;
};

const emptyForm: AreaForm = {
  building: "",
  floor: "",
  room: "",
  grid_line: "",
};

const inputClassName =
  "w-full rounded-lg border border-slate-300 bg-white px-4 py-3 text-sm text-slate-900 outline-none transition focus:border-amber-500 focus:ring-2 focus:ring-amber-100 disabled:bg-slate-100";

const locationFields: {
  key: keyof AreaForm;
  label: string;
  placeholder: string;
  required: boolean;
}[] = [
  {
    key: "building",
    label: "Building",
    placeholder: "e.g. Building A",
    required: true,
  },
  {
    key: "floor",
    label: "Floor",
    placeholder: "e.g. Floor 2",
    required: false,
  },
  {
    key: "room",
    label: "Room",
    placeholder: "e.g. Room 204",
    required: false,
  },
  {
    key: "grid_line",
    label: "Grid line",
    placeholder: "e.g. B-3",
    required: false,
  },
];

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
      case 404:
        return "This project is unavailable or you do not have access.";
      case 409:
        return error.message;
      case 422:
        return "Invalid site area information. Please check your input.";
      default:
        return error.message;
    }
  }

  return "Unable to connect to the server. Please try again.";
}

// Page entry point.
// Runtime route parameters must be accessed inside Suspense.
export default function ProjectDetailsPage() {
  return (
    <Suspense
      fallback={
        <div
          role="status"
          className="flex min-h-screen flex-col items-center justify-center bg-slate-100"
        >
          <div className="h-9 w-9 animate-spin rounded-full border-4 border-slate-200 border-t-amber-500" />

          <p className="mt-4 text-sm text-slate-500">
            Loading project...
          </p>
        </div>
      }
    >
      <WorkspaceLayout
        title="Project details"
        description="Manage project information and construction site areas"
      >
        <ProjectRouteContent />
      </WorkspaceLayout>
    </Suspense>
  );
}
     

// Read the dynamic project ID inside the Suspense boundary.
function ProjectRouteContent() {
  const { id } = useParams<{ id: string }>();

  return (
    <ProjectDetailsContent
      key={id}
      projectId={id}
    />
  );
}

function ProjectDetailsContent({
  projectId,
}: {
  projectId: string;
}) {
  const { csrfToken } = useAuth();

  const [project, setProject] =
    useState<ProjectListItem | null>(null);

  const [areas, setAreas] = useState<SiteArea[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);
  const [membersRevision, setMembersRevision] = useState(0);

  const [search, setSearch] = useState("");
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [form, setForm] = useState<AreaForm>(emptyForm);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [formError, setFormError] = useState("");
  const [successMessage, setSuccessMessage] = useState("");

  const pendingRequest = useRef<PendingRequest | null>(null);
  const submittingRef = useRef(false);

  const canCreateAreas =
    project?.role === "engineer" &&
    project.status === "active";

  // Load project information and authorized site areas.
  useEffect(() => {
    const controller = new AbortController();

    async function loadProject() {
      try {
        const projects = await getProjects(controller.signal);

        const selectedProject = projects.find(
          (item) => item.id === projectId,
        );

        if (!selectedProject) {
          throw new ApiError(
            404,
            "Project not found",
          );
        }

        const siteAreas = await getSiteAreas(
          projectId,
          controller.signal,
        );

        if (!controller.signal.aborted) {
          setProject(selectedProject);
          setAreas(siteAreas);
          setLoadError("");
        }
      } catch (error: unknown) {
        if (!controller.signal.aborted) {
          setProject(null);
          setAreas([]);
          setLoadError(getErrorMessage(error));
        }
      } finally {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      }
    }

    void loadProject();

    return () => controller.abort();
  }, [projectId, refreshKey]);

  function refreshProject() {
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

    // Preserve input for a potentially committed request.
    if (!pendingRequest.current) {
      setForm(emptyForm);
    }
  }

  function updateField(
    field: keyof AreaForm,
    value: string,
  ) {
    setForm((current) => ({
      ...current,
      [field]: value,
    }));
  }

  async function handleCreateArea(
    event: FormEvent<HTMLFormElement>,
  ) {
    event.preventDefault();

    if (submittingRef.current) {
      return;
    }

    setFormError("");
    setSuccessMessage("");

    if (!canCreateAreas) {
      setFormError(
        "You do not have permission to create site areas.",
      );
      return;
    }

    if (!csrfToken) {
      setFormError(
        "Your session could not be verified. Please refresh the page.",
      );
      return;
    }

    const data: SiteAreaCreate = {
      building: form.building.trim(),
      floor: form.floor.trim() || null,
      room: form.room.trim() || null,
      grid_line: form.grid_line.trim() || null,
    };

    if (!data.building) {
      setFormError("Building name is required.");
      return;
    }

    if (
      Object.values(data).some(
        (value) =>
          typeof value === "string" &&
          value.length > 200,
      )
    ) {
      setFormError(
        "Each location field must contain at most 200 characters.",
      );
      return;
    }

    const payload = JSON.stringify(data);

    submittingRef.current = true;
    setIsSubmitting(true);

    try {
      // Reuse the request ID for the same normalized input.
      if (
        !pendingRequest.current ||
        pendingRequest.current.payload !== payload
      ) {
        pendingRequest.current = {
          payload,
          requestId: crypto.randomUUID(),
        };
      }

      const newArea = await createSiteArea(
        projectId,
        data,
        csrfToken,
        pendingRequest.current.requestId,
      );

      setAreas((current) => [
        newArea,
        ...current.filter(
          (area) => area.id !== newArea.id,
        ),
      ]);

      pendingRequest.current = null;

      setForm(emptyForm);
      setIsFormOpen(false);
      setSearch("");

      setSuccessMessage(
        `Site area "${newArea.building}" created successfully.`,
      );

      refreshProject();
    } catch (error: unknown) {
      // Keep the request ID after ambiguous failures.
      if (
        error instanceof ApiError &&
        [400, 401, 403, 404, 422].includes(error.status)
      ) {
        pendingRequest.current = null;
      }

      setFormError(getErrorMessage(error));

      if (
        error instanceof ApiError &&
        [401, 403, 404].includes(error.status)
      ) {
        refreshProject();
      }
    } finally {
      submittingRef.current = false;
      setIsSubmitting(false);
    }
  }

  const activeCount = areas.filter(
    (area) => area.active,
  ).length;

  const filteredAreas = areas.filter((area) => {
    const query = search.trim().toLowerCase();

    return [
      area.building,
      area.floor,
      area.room,
      area.grid_line,
    ].some(
      (value) =>
        value?.toLowerCase().includes(query),
    );
  });

  return (
    <>
      {/* Back navigation */}
      <Link
        href="/projects"
        className="inline-flex items-center gap-2 text-sm font-semibold text-amber-700 hover:underline"
      >
        <span aria-hidden="true">←</span>
        Back to projects
      </Link>

      {isLoading ? (
        <div
          role="status"
          className="rounded-xl border border-slate-200 bg-white p-12 text-center"
        >
          <div className="mx-auto h-9 w-9 animate-spin rounded-full border-4 border-slate-200 border-t-amber-500" />

          <p className="mt-4 text-sm text-slate-500">
            Loading project information...
          </p>
        </div>
      ) : loadError || !project ? (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 p-6"
        >
          <h2 className="font-bold text-red-800">
            Unable to load project
          </h2>

          <p className="mt-2 text-sm text-red-700">
            {loadError || "Project unavailable."}
          </p>

          <button
            type="button"
            onClick={refreshProject}
            className="mt-4 rounded-lg bg-red-700 px-4 py-2 text-sm font-semibold text-white"
          >
            Try again
          </button>
        </div>
      ) : (
        <>
          {/* Project information */}
          <div className="rounded-xl bg-slate-950 p-6 text-white md:p-8">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-xs font-semibold uppercase tracking-widest text-amber-400">
                Project details
              </p>

              <span
                className={`rounded-full px-3 py-1 text-xs font-semibold ${
                  project.status === "active"
                    ? "bg-emerald-900 text-emerald-300"
                    : "bg-slate-800 text-slate-300"
                }`}
              >
                {project.status === "active"
                  ? "Active"
                  : "Archived"}
              </span>
            </div>

            <h2 className="mt-4 break-words text-3xl font-bold">
              {project.name}
            </h2>

            <dl className="mt-6 grid gap-5 sm:grid-cols-2">
              <div>
                <dt className="text-xs uppercase tracking-wider text-slate-400">
                  Your role
                </dt>

                <dd className="mt-2 font-semibold capitalize">
                  {project.role}
                </dd>
              </div>

              <div>
                <dt className="text-xs uppercase tracking-wider text-slate-400">
                  Created
                </dt>

                <dd className="mt-2 font-semibold">
                  {formatDate(project.created_at)}
                </dd>
              </div>
            </dl>
          </div>

          <ProjectMembers project={project} refresh={refreshProject}
            onMembersLoaded={() => setMembersRevision((value) => value + 1)} />

          <ProjectDefects project={project} areas={areas} onAreasLoaded={setAreas}
            membersRevision={membersRevision} />

          {/* Site area statistics */}
          <div className="grid gap-4 sm:grid-cols-3">
            {[
              {
                label: "Total site areas",
                value: areas.length,
                color: "text-slate-900",
              },
              {
                label: "Active areas",
                value: activeCount,
                color: "text-emerald-700",
              },
              {
                label: "Inactive areas",
                value: areas.length - activeCount,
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

                <p
                  className={`mt-3 text-3xl font-bold ${item.color}`}
                >
                  {item.value}
                </p>
              </div>
            ))}
          </div>

          {/* Site area section heading */}
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-2xl font-bold">
                Site areas
              </h2>

              <p className="mt-2 text-sm text-slate-500">
                Organize buildings, floors, rooms and
                grid locations for defect inspections.
              </p>
            </div>

            {canCreateAreas && !isFormOpen && (
              <button
                type="button"
                onClick={openCreateForm}
                className="rounded-lg bg-amber-400 px-5 py-3 text-sm font-semibold text-slate-950 transition hover:bg-amber-500"
              >
                + New Site Area
              </button>
            )}
          </div>

          {/* Read-only permission notice */}
          {!canCreateAreas && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm text-slate-600">
              {project.status === "archived"
                ? "This project is archived. Site area creation is disabled."
                : "You have read-only access to site areas in this project."}
            </div>
          )}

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

          {/* Create site area form */}
          {canCreateAreas && isFormOpen && (
            <div className="rounded-xl border border-amber-200 bg-white p-6 shadow-sm">
              <h3 className="text-lg font-bold">
                Create a new site area
              </h3>

              <p className="mt-1 text-sm text-slate-500">
                Building is required. Other location
                details are optional.
              </p>

              <form
                onSubmit={handleCreateArea}
                className="mt-6 space-y-5"
              >
                <div className="grid gap-5 sm:grid-cols-2">
                  {locationFields.map((field) => (
                    <div key={field.key}>
                      <label
                        htmlFor={`area-${field.key}`}
                        className="mb-2 block text-sm font-semibold"
                      >
                        {field.label}

                        {field.required ? (
                          <span className="ml-1 text-red-500">
                            *
                          </span>
                        ) : (
                          <span className="ml-2 text-xs font-normal text-slate-500">
                            Optional
                          </span>
                        )}
                      </label>

                      <input
                        id={`area-${field.key}`}
                        name={field.key}
                        type="text"
                        value={form[field.key]}
                        onChange={(event) =>
                          updateField(
                            field.key,
                            event.target.value,
                          )
                        }
                        placeholder={field.placeholder}
                        required={field.required}
                        maxLength={200}
                        disabled={isSubmitting}
                        className={inputClassName}
                      />
                    </div>
                  ))}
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
                    className="rounded-lg border border-slate-300 px-5 py-3 text-sm font-semibold hover:bg-slate-50 disabled:opacity-50"
                  >
                    Cancel
                  </button>

                  <button
                    type="submit"
                    disabled={
                      isSubmitting ||
                      !form.building.trim()
                    }
                    className="rounded-lg bg-slate-950 px-5 py-3 text-sm font-semibold text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {isSubmitting
                      ? "Creating site area..."
                      : "Create Site Area"}
                  </button>
                </div>
              </form>
            </div>
          )}

          {/* Search and refresh */}
          <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:flex-row">
            <input
              type="search"
              aria-label="Search site areas"
              value={search}
              onChange={(event) =>
                setSearch(event.target.value)
              }
              placeholder="Search building, floor, room or grid..."
              className={inputClassName}
            />

            <button
              type="button"
              onClick={refreshProject}
              disabled={isSubmitting}
              className="rounded-lg border border-slate-300 px-5 py-3 text-sm font-semibold hover:bg-slate-50 disabled:opacity-50"
            >
              Refresh
            </button>
          </div>

          {/* Site area list */}
          {areas.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white p-12 text-center shadow-sm">
              <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-xl bg-amber-50 text-2xl font-bold text-amber-600">
                A
              </div>

              <h3 className="mt-4 text-lg font-bold">
                No site areas yet
              </h3>

              <p className="mx-auto mt-2 max-w-md text-sm text-slate-500">
                {canCreateAreas
                  ? "Create the first site area to organize construction locations."
                  : "Site areas will appear here when a project engineer creates them."}
              </p>

              {canCreateAreas && !isFormOpen && (
                <button
                  type="button"
                  onClick={openCreateForm}
                  className="mt-6 rounded-lg bg-amber-400 px-5 py-3 text-sm font-semibold text-slate-950 hover:bg-amber-500"
                >
                  Create your first site area
                </button>
              )}
            </div>
          ) : filteredAreas.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
              <h3 className="font-bold">
                No matching site areas
              </h3>

              <p className="mt-2 text-sm text-slate-500">
                Try a different search term.
              </p>

              <button
                type="button"
                onClick={() => setSearch("")}
                className="mt-4 text-sm font-semibold text-amber-700 hover:underline"
              >
                Clear search
              </button>
            </div>
          ) : (
            <section aria-label="Site area list">
              <p className="mb-4 text-sm text-slate-500">
                Showing {filteredAreas.length} of{" "}
                {areas.length} site areas
              </p>

              <div className="grid gap-4 lg:grid-cols-2">
                {filteredAreas.map((area) => (
                  <article
                    key={area.id}
                    className="min-w-0 rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-amber-300"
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
                          area.active
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-slate-100 text-slate-600"
                        }`}
                      >
                        {area.active ? "Active" : "Inactive"}
                      </span>
                    </div>

                    <h3 className="mt-4 break-words text-lg font-bold">
                      {area.building}
                    </h3>

                    <dl className="mt-5 grid gap-4 border-t border-slate-100 pt-4 sm:grid-cols-3">
                      {[
                        {
                          label: "Floor",
                          value: area.floor,
                        },
                        {
                          label: "Room",
                          value: area.room,
                        },
                        {
                          label: "Grid line",
                          value: area.grid_line,
                        },
                      ].map((field) => (
                        <div
                          key={field.label}
                          className="min-w-0"
                        >
                          <dt className="text-xs font-medium uppercase tracking-wider text-slate-500">
                            {field.label}
                          </dt>

                          <dd className="mt-2 break-words text-sm font-semibold">
                            {field.value || "Not specified"}
                          </dd>
                        </div>
                      ))}
                    </dl>
                  </article>
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </>
  );
}
