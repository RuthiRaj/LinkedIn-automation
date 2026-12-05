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

export interface Connection {
  id: string;
  first_name: string;
  last_name: string;
  company: string;
  position: string;
  linkedin_url: string | null;
  email: string | null;
  connected_on: string | null;
  status: "active" | "archived";
  last_contacted_on: string | null;
  next_follow_up_on: string | null;
  follow_up_note: string | null;
  tags: Tag[];
}

export interface ConnectionDetail extends Connection {
  notes: Note[];
}

export interface ConnectionList {
  items: Connection[];
  next_cursor: string | null;
}

export interface Note {
  id: string;
  body: string;
  created_at: string;
}

export interface Tag {
  id: string;
  name: string;
  color: string;
}

export interface ImportRecord {
  id: string;
  filename: string;
  byte_size: number;
  total_rows: number;
  imported_count: number;
  duplicate_count: number;
  skipped_count: number;
  errors: { row: string; reason: string }[];
  warning_count: number;
  created_at: string;
}

export interface FollowUpReason {
  code: string;
  detail: string | null;
  days: number | null;
}

export interface FollowUp {
  connection: Connection;
  reasons: FollowUpReason[];
}

export interface FollowUpList {
  window: "this_week" | "next_7_days" | "overdue";
  items: FollowUp[];
}

export type FollowUpWindow = FollowUpList["window"];
export type ConnectionSort = "name" | "company" | "last_contacted" | "next_follow_up";
export type ConnectionStatusFilter = "active" | "archived" | "all";

export interface ConnectionQuery {
  q?: string | undefined;
  tag?: string | undefined;
  status?: ConnectionStatusFilter | undefined;
  sort?: ConnectionSort | undefined;
  limit?: number | undefined;
  cursor?: string | undefined;
}

function withQuery(path: string, params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") {
      search.set(key, String(value));
    }
  }
  const query = search.toString();
  return query ? `${path}?${query}` : path;
}

export const api = {
  config: (): Promise<PublicConfig> => request<PublicConfig>("/config"),
  me: (): Promise<Me> => request<Me>("/auth/me"),
  logout: (): Promise<void> => request<void>("/auth/logout", { method: "POST" }),

  // Network CRM (Phase 2) — only routes documented in docs/API.md.
  importConnections: (file: File): Promise<ImportRecord> => {
    const body = new FormData();
    body.append("file", file);
    return request<ImportRecord>("/connections/import", { method: "POST", body });
  },
  listImports: (): Promise<ImportRecord[]> => request<ImportRecord[]>("/imports"),
  deleteImport: (importId: string): Promise<void> =>
    request<void>(`/imports/${importId}`, { method: "DELETE" }),

  listConnections: (query: ConnectionQuery = {}): Promise<ConnectionList> =>
    request<ConnectionList>(
      withQuery("/connections", {
        q: query.q,
        tag: query.tag,
        status: query.status,
        sort: query.sort,
        limit: query.limit,
        cursor: query.cursor,
      }),
    ),
  getConnection: (id: string): Promise<ConnectionDetail> =>
    request<ConnectionDetail>(`/connections/${id}`),
  patchConnection: (
    id: string,
    patch: Partial<Pick<Connection, "last_contacted_on" | "next_follow_up_on" | "follow_up_note" | "status">>,
  ): Promise<ConnectionDetail> =>
    request<ConnectionDetail>(`/connections/${id}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  deleteConnection: (id: string): Promise<void> =>
    request<void>(`/connections/${id}`, { method: "DELETE" }),

  addNote: (connectionId: string, bodyText: string): Promise<Note> =>
    request<Note>(`/connections/${connectionId}/notes`, {
      method: "POST",
      body: JSON.stringify({ body: bodyText }),
    }),

  listTags: (): Promise<Tag[]> => request<Tag[]>("/tags"),
  createTag: (name: string, color?: string): Promise<Tag> =>
    request<Tag>("/tags", { method: "POST", body: JSON.stringify({ name, color }) }),
  setConnectionTags: (connectionId: string, tagIds: string[]): Promise<Tag[]> =>
    request<Tag[]>(`/connections/${connectionId}/tags`, {
      method: "PUT",
      body: JSON.stringify({ tag_ids: tagIds }),
    }),

  followUps: (window: FollowUpWindow): Promise<FollowUpList> =>
    request<FollowUpList>(withQuery("/connections/follow-ups", { window })),
};

/** Full-page navigation: the OAuth handshake must not happen inside fetch(). */
export function linkedinLoginUrl(): string {
  return apiUrl("/auth/linkedin/authorize");
}
