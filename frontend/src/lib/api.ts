/**
 * The only place that talks to the API.
 *
 * Cookies are the credential: `credentials: "include"` on every call, and the
 * CSRF token from `GET /auth/me` is echoed on every mutating request.
 */

export type Environment = "dev" | "test" | "staging" | "prod";

export interface User {
  id: string;
  kind: "linkedin" | "demo";
  name: string | null;
  email: string | null;
  picture_url: string | null;
  timezone: string;
}

export interface Me {
  user: User;
  csrf_token: string;
  linkedin_connected: boolean;
}

export interface PublicConfig {
  environment: Environment;
  demo_enabled: boolean;
  publish_enabled: boolean;
  ai_enabled: boolean;
  linkedin_configured: boolean;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

let csrfToken: string | null = null;

export function setCsrfToken(token: string | null): void {
  csrfToken = token;
}

export function getCsrfToken(): string | null {
  return csrfToken;
}

export function apiUrl(path: string): string {
  return `${API_BASE}/api/v1${path}`;
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  // Let the browser set the multipart boundary for FormData (CSV upload);
  // only string bodies are JSON here.
  if (typeof init.body === "string") {
    headers.set("Content-Type", "application/json");
  }
  if (method !== "GET" && method !== "HEAD" && csrfToken) {
    headers.set("X-CSRF-Token", csrfToken);
  }

  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
      ...init,
      method,
      headers,
      credentials: "include",
    });
  } catch {
    throw new ApiError(0, "network_error", "The server could not be reached.");
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const problem = body as { title?: string; detail?: string } | null;
    throw new ApiError(
      response.status,
      problem?.title ?? "request_failed",
      problem?.detail ?? "Something went wrong. Please try again.",
    );
  }
  return body as T;
}

export const api = {
  config: (): Promise<PublicConfig> => request<PublicConfig>("/config"),
  me: (): Promise<Me> => request<Me>("/auth/me"),
  logout: (): Promise<void> => request<void>("/auth/logout", { method: "POST" }),
};

/** Full-page navigation: the OAuth handshake must not happen inside fetch(). */
export function linkedinLoginUrl(): string {
  return apiUrl("/auth/linkedin/authorize");
}
