const API_URL = process.env.NEXT_PUBLIC_API_URL;

export class ApiError extends Error {
  readonly status: number;
  readonly detail: unknown;

  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export type ApiRequestOptions = RequestInit & {
  csrfToken?: string;
  requestId?: string;
};

export type ApiResponse<T> = {
  data: T;
  headers: Headers;
};

export function apiUrl(endpoint: string): string {
  if (!API_URL) {
    throw new Error("NEXT_PUBLIC_API_URL is not configured.");
  }

  if (!endpoint.startsWith("/") || endpoint.startsWith("//")) {
    throw new Error("Invalid API endpoint.");
  }

  return `${API_URL.replace(/\/+$/, "")}${endpoint}`;
}

export async function apiRequest<T>(
  endpoint: string,
  options: ApiRequestOptions = {},
): Promise<ApiResponse<T>> {
  const { csrfToken, requestId, ...requestOptions } = options;
  const headers = new Headers(requestOptions.headers);

  headers.set("Accept", "application/json");

  if (
    requestOptions.body &&
    typeof requestOptions.body === "string" &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }

  if (csrfToken) {
    headers.set("X-CSRF-Token", csrfToken);
  }

  if (requestId) {
    headers.set("X-Request-ID", requestId);
  }

  const response = await fetch(
    apiUrl(endpoint),
    {
      ...requestOptions,
      headers,
      credentials: "include",
      cache: "no-store",
    },
  );

  if (!response.ok) {
    const errorBody = await response.json().catch(() => null);

    const message =
      typeof errorBody?.detail === "string"
        ? errorBody.detail
        : `Request failed with status ${response.status}.`;

    throw new ApiError(
      response.status,
      message,
      errorBody?.detail,
    );
  }

  const data =
    response.status === 204
      ? undefined
      : await response.json();

  return {
    data: data as T,
    headers: response.headers,
  };
}

export async function apiDownload(
  endpoint: string,
  options: RequestInit = {},
): Promise<Blob> {
  const response = await fetch(apiUrl(endpoint), {
    ...options,
    credentials: "include",
    cache: "no-store",
  });

  if (!response.ok) {
    const errorBody = await response.json().catch(() => null);

    const message =
      typeof errorBody?.detail === "string"
        ? errorBody.detail
        : `Request failed with status ${response.status}.`;

    throw new ApiError(
      response.status,
      message,
      errorBody?.detail,
    );
  }

  return response.blob();
}