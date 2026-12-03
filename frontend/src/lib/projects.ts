import { apiRequest } from "./api";

export type ProjectStatus = "active" | "archived";

export type ProjectRole = "engineer" | "contractor";

export type Project = {
  id: string;
  name: string;
  created_by: string;
  created_at: string;
  status: ProjectStatus;
};

export type ProjectMembership = {
  project_id: string;
  user_id: string;
  role: ProjectRole;
  active: boolean;
  removed_at: string | null;
};

export type ProjectListItem = Project & {
  role: ProjectRole;
};

export type ProjectCreate = {
  name: string;
};

export type ProjectCreateResponse = {
  project: Project;
  membership: ProjectMembership;
};

export type SiteArea = {
  id: string;
  project_id: string;
  building: string;
  floor: string | null;
  room: string | null;
  grid_line: string | null;
  active: boolean;
};

export type SiteAreaCreate = {
  building: string;
  floor?: string | null;
  room?: string | null;
  grid_line?: string | null;
};


// Project API functions

export async function getProjects(
  signal?: AbortSignal,
): Promise<ProjectListItem[]> {
  const response = await apiRequest<ProjectListItem[]>(
    "/projects",
    {
      method: "GET",
      signal,
    },
  );

  return response.data;
}


export async function createProject(
  data: ProjectCreate,
  csrfToken: string,
  requestId: string,
): Promise<ProjectCreateResponse> {
  const response = await apiRequest<ProjectCreateResponse>(
    "/projects",
    {
      method: "POST",
      body: JSON.stringify(data),
      csrfToken,
      requestId,
    },
  );

  return response.data;
}


// Site area API functions

export async function getSiteAreas(
  projectId: string,
  signal?: AbortSignal,
): Promise<SiteArea[]> {
  const response = await apiRequest<SiteArea[]>(
    `/projects/${encodeURIComponent(projectId)}/areas`,
    {
      method: "GET",
      signal,
    },
  );

  return response.data;
}


export async function createSiteArea(
  projectId: string,
  data: SiteAreaCreate,
  csrfToken: string,
  requestId: string,
): Promise<SiteArea> {
  const response = await apiRequest<SiteArea>(
    `/projects/${encodeURIComponent(projectId)}/areas`,
    {
      method: "POST",
      body: JSON.stringify(data),
      csrfToken,
      requestId,
    },
  );

  return response.data;
}