// Small client for the FastAPI backend.
// Every response is either { success: true, data } or
// { success: false, error: { code, message, field } }.

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api";
const CSRF_COOKIE_NAME = process.env.NEXT_PUBLIC_CSRF_COOKIE_NAME ?? "sitediary_csrf";
const CSRF_HEADER_NAME = "X-CSRF-Token";

export class ApiRequestError extends Error {
  readonly status: number;
  readonly code: string;
  readonly field: string | null;

  constructor(status: number, code: string, message: string, field: string | null) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.code = code;
    this.field = field;
  }
}

interface ErrorBody {
  success: false;
  error: { code: string; message: string; field: string | null };
}

interface SuccessBody<T> {
  success: true;
  data: T;
}

/** Turns a backend path such as "/defects/1/photos/2" into a full URL. */
export function apiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const prefix = `${name}=`;
  for (const part of document.cookie.split(";")) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return null;
}

async function handle<T>(response: Response): Promise<T> {
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    // Non-JSON body (e.g. a proxy error page); handled below.
  }

  if (response.ok && body !== null && (body as SuccessBody<T>).success) {
    return (body as SuccessBody<T>).data;
  }

  const error = (body as ErrorBody | null)?.error;
  throw new ApiRequestError(
    response.status,
    error?.code ?? "UNKNOWN_ERROR",
    error?.message ?? "Something went wrong. Please try again.",
    error?.field ?? null,
  );
}

export async function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(apiUrl(path), {
    method: "GET",
    credentials: "include",
    headers: { Accept: "application/json" },
    cache: "no-store",
    signal,
  });
  return handle<T>(response);
}

export async function apiPost<T>(path: string, body: unknown, idempotencyKey: string): Promise<T> {
  const headers: Record<string, string> = {
    Accept: "application/json",
    "Content-Type": "application/json",
    "Idempotency-Key": idempotencyKey,
  };
  const csrf = readCookie(CSRF_COOKIE_NAME);
  if (csrf) headers[CSRF_HEADER_NAME] = csrf;

  const response = await fetch(apiUrl(path), {
    method: "POST",
    credentials: "include",
    headers,
    body: JSON.stringify(body),
  });
  return handle<T>(response);
}

export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}
