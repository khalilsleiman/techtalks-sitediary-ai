export type User = {
  id: string;
  full_name: string;
  can_create_projects: boolean;
};
export type Project = {
  id: string;
  name: string;
  status: "active" | "archived";
  role: "engineer" | "contractor";
  created_at: string;
  created_by: string;
};
export type Area = {
  id: string;
  project_id: string;
  label: string;
  building: string;
  floor: string | null;
  room: string | null;
  grid_line: string | null;
};
export type ProjectDetail = Project & { areas: Area[] };

const base = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000"
).replace(/\/$/, "");
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function request<T>(
  path: string,
  data?: Record<string, string>,
  key?: string,
): Promise<T> {
  const headers = new Headers();
  if (data) {
    headers.set("Content-Type", "application/json");
    const csrf = document.cookie
      .split("; ")
      .find((row) => row.startsWith("site_project_csrf="));
    if (csrf)
      headers.set("X-CSRF-Token", decodeURIComponent(csrf.split("=")[1]));
  }
  if (key) headers.set("Idempotency-Key", key);
  const response = await fetch(base + path, {
    method: data ? "POST" : "GET",
    credentials: "include",
    cache: "no-store",
    headers,
    body: data ? JSON.stringify(data) : undefined,
  });
  if (response.status === 204) return undefined as T;
  const result = await response.json();
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/auth/"))
      window.dispatchEvent(new Event("projects-session-expired"));
    const prefix = result.error?.field ? result.error.field + ": " : "";
    throw new ApiError(
      response.status,
      prefix + (result.error?.message || "Request failed."),
    );
  }
  return result.data as T;
}

export function errorMessage(error: unknown) {
  return error instanceof Error
    ? error.message
    : "Could not complete the request.";
}
