import { apiRequest } from "./api";

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  can_create_projects: boolean;
}

export interface LoginCredentials {
  email: string;
  password: string;
}

interface LoginResponse {
  user: User;
}

export interface AuthSession {
  user: User;
  csrfToken: string;
}

function extractCsrfToken(headers: Headers): string {
  const csrfToken = headers.get("X-CSRF-Token");

  if (!csrfToken) {
    throw new Error("CSRF token missing from authentication response.");
  }

  return csrfToken;
}

export async function login(
  credentials: LoginCredentials,
): Promise<AuthSession> {
  const response = await apiRequest<LoginResponse>(
    "/auth/login",
    {
      method: "POST",
      body: JSON.stringify(credentials),
    },
  );

  return {
    user: response.data.user,
    csrfToken: extractCsrfToken(response.headers),
  };
}

export async function getCurrentUser(): Promise<AuthSession> {
  const response = await apiRequest<User>("/auth/me", {
    method: "GET",
  });

  return {
    user: response.data,
    csrfToken: extractCsrfToken(response.headers),
  };
}

export async function logout(
  csrfToken: string,
): Promise<void> {
  await apiRequest<void>("/auth/logout", {
    method: "POST",
    csrfToken,
  });
}