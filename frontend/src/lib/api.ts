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

// Phase 3: Job Tracker types
export interface Job {
  id: string;
  role_title: string;
  company: string;
  location: string;
  employment_type: string;
  status: "saved" | "applied" | "interview" | "offer" | "rejected";
  sort_order: number;
  skills: string[];
  seniority: string;
  years: number | null;
  comp_hints: string[];
  keywords: string[];
  created_at: string;
  updated_at: string;
}

export interface PaginatedJobs {
  total: number;
  items: Job[];
}

export interface JobDetail extends Job {
  jd_text: string;
  artifacts: JobArtifact[];
}

export interface JobArtifact {
  id: string;
  job_id: string;
  kind: string;
  type: string;
  content: string;
  gaps: string[];
  gaps_detected: string[];
  generation_metadata: Record<string, unknown>;
  version: number;
  created_at: string;
}

export interface PaginatedArtifacts {
  total: number;
  items: JobArtifact[];
}

export interface ProfileExperience {
  title?: string;
  company?: string;
  dates?: string;
  highlights?: string[];
}

export interface ProfileEducation {
  institution?: string;
  degree?: string;
  dates?: string;
}

export interface UserProfile {
  id: string;
  summary: string;
  skills: string[];
  experience: ProfileExperience[];
  education: ProfileEducation[];
  achievements: string[];
  linkedin_url: string;
  portfolio_url: string;
  created_at: string;
  updated_at: string;
}

export interface AICredential {
  id: string;
  key_hint: string;
  rotated_at: string;
}

export interface AIUsageEvent {
  id: string;
  provider: string;
  feature: string;
  model: string;
  input_tokens: number;
  output_tokens: number;
  latency_ms: number;
  status: string;
  error_code: string | null;
  created_at: string;
}

export interface AIConfig {
  ai_enabled: boolean;
  provider: string;
  model_fast: string;
  model_quality: string;
  base_url?: string | null;
}

// Phase 4A: Outreach Drafter types
export type OutreachAngle = "shared_context" | "specific_compliment" | "direct_ask";

export interface OutreachNote {
  angle: OutreachAngle;
  text: string;
}

export interface OutreachFollowUp {
  step: 1 | 2 | 3;
  text: string;
}

export interface OutreachDraft {
  id: string;
  person_name: string;
  target_text: string;
  goal: string;
  notes: OutreachNote[];
  follow_ups: OutreachFollowUp[];
  generation_metadata: Record<string, unknown>;
  created_at: string;
}

export interface PaginatedOutreach {
  total: number;
  items: OutreachDraft[];
}

export interface OutreachCreate {
  person_name?: string;
  target_text: string;
  goal?: string;
}

// Helper types for creation payloads
export type JobCreate = {
  role_title: string;
  company: string;
  location?: string;
  employment_type?: string;
  jd_text?: string;
  status?: Job["status"];
  extract?: boolean;
};

export interface JobPatch {
  role_title?: string;
  company?: string;
  location?: string;
  employment_type?: string;
  jd_text?: string;
  status?: Job["status"];
  sort_order?: number;
  extract?: boolean;
}

export interface UserProfileCreate {
  summary?: string;
  skills?: string[];
  experience?: ProfileExperience[];
  education?: ProfileEducation[];
  achievements?: string[];
  linkedin_url?: string;
  portfolio_url?: string;
}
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

  // Phase 3: Job Tracker
  listJobs: (params?: { status?: string; limit?: number; offset?: number }): Promise<PaginatedJobs> =>
    request<PaginatedJobs>(
      withQuery("/jobs", {
        status: params?.status,
        limit: params?.limit,
        offset: params?.offset,
      }),
    ),
  getJob: (id: string): Promise<JobDetail> => request<JobDetail>(`/jobs/${id}`),
  createJob: (payload: JobCreate): Promise<Job> =>
    request<Job>("/jobs", { method: "POST", body: JSON.stringify(payload) }),
  updateJob: (id: string, patch: JobPatch): Promise<Job> =>
    request<Job>(`/jobs/${id}`, { method: "PATCH", body: JSON.stringify(patch) }),
  deleteJob: (id: string): Promise<void> =>
    request<void>(`/jobs/${id}`, { method: "DELETE" }),
  reorderJobs: (jobIds: string[]): Promise<void> =>
    request<void>("/jobs/reorder", { method: "POST", body: JSON.stringify(jobIds) }),

  generateArtifact: (
    jobId: string,
    payload: { type: "cover_letter" | "resume_bullets" | "interview_prep"; profile_id?: string },
  ): Promise<JobArtifact> =>
    request<JobArtifact>(`/jobs/${jobId}/artifacts`, {
      method: "POST",
      body: JSON.stringify({ type: payload.type, profile_id: payload.profile_id }),
    }),
  listArtifacts: (jobId: string): Promise<PaginatedArtifacts> =>
    request<PaginatedArtifacts>(`/jobs/${jobId}/artifacts`),
  getArtifact: (artifactId: string): Promise<JobArtifact> =>
    request<JobArtifact>(`/jobs/artifacts/${artifactId}`),

  // Phase 3: Profile
  getProfile: (): Promise<UserProfile> => request<UserProfile>("/profile"),
  createProfile: (payload: UserProfileCreate): Promise<UserProfile> =>
    request<UserProfile>("/profile", { method: "POST", body: JSON.stringify(payload) }),
  updateProfile: (payload: Partial<UserProfile>): Promise<UserProfile> =>
    request<UserProfile>("/profile", { method: "PATCH", body: JSON.stringify(payload) }),

  // Phase 3: AI Provider
  getAIConfig: (): Promise<AIConfig> => request<AIConfig>("/ai/config"),
  getAICredential: (): Promise<AICredential | null> => request<AICredential | null>("/ai/credential"),
  setAICredential: (apiKey: string): Promise<AICredential> =>
    request<AICredential>("/ai/credential", {
      method: "PUT",
      body: JSON.stringify({ api_key: apiKey }),
    }),
  deleteAICredential: (): Promise<void> =>
    request<void>("/ai/credential", { method: "DELETE" }),
  listAIUsage: (params?: { limit?: number; offset?: number }): Promise<AIUsageEvent[]> =>
    request<AIUsageEvent[]>(
      withQuery("/ai/usage", {
        limit: params?.limit,
        offset: params?.offset,
      }),
    ),

  // Phase 4A: Outreach Drafter
  listOutreach: (params?: { limit?: number; offset?: number }): Promise<PaginatedOutreach> =>
    request<PaginatedOutreach>(
      withQuery("/outreach", {
        limit: params?.limit,
        offset: params?.offset,
      }),
    ),
  createOutreach: (payload: OutreachCreate): Promise<OutreachDraft> =>
    request<OutreachDraft>("/outreach", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getOutreach: (id: string): Promise<OutreachDraft> => request<OutreachDraft>(`/outreach/${id}`),
  deleteOutreach: (id: string): Promise<void> =>
    request<void>(`/outreach/${id}`, { method: "DELETE" }),
};

/** Full-page navigation: the OAuth handshake must not happen inside fetch(). */
export function linkedinLoginUrl(): string {
  return apiUrl("/auth/linkedin/authorize");
}
