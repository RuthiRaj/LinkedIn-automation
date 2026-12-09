/**
 * Fake demo data for component tests. Never a real account's content.
 */

import type {
  AIConfig,
  AICredential,
  AIUsageEvent,
  Connection,
  ConnectionDetail,
  ImportRecord,
  Job,
  JobArtifact,
  JobDetail,
  OutreachDraft,
  Tag,
  UserProfile,
} from "../lib/api";

export const hiringTag: Tag = { id: "tag-hiring", name: "Hiring", color: "#2563eb" };
export const alumniTag: Tag = { id: "tag-alumni", name: "Alumni", color: "#7c3aed" };

export function makeConnection(overrides: Partial<Connection> = {}): Connection {
  return {
    id: "conn-1",
    first_name: "Ada",
    last_name: "Lovelace",
    company: "Analytical Engines",
    position: "Founder",
    linkedin_url: "https://www.linkedin.com/in/ada-lovelace",
    email: null,
    connected_on: "2026-01-15",
    status: "active",
    last_contacted_on: null,
    next_follow_up_on: null,
    follow_up_note: null,
    tags: [],
    ...overrides,
  };
}

export function makeConnectionDetail(
  overrides: Partial<ConnectionDetail> = {},
): ConnectionDetail {
  return { ...makeConnection(), notes: [], ...overrides };
}

export function makeImport(overrides: Partial<ImportRecord> = {}): ImportRecord {
  return {
    id: "import-1",
    filename: "Connections.csv",
    byte_size: 81_234,
    total_rows: 400,
    imported_count: 395,
    duplicate_count: 4,
    skipped_count: 1,
    errors: [{ row: "12", reason: "missing_name" }],
    warning_count: 0,
    created_at: "2026-12-04T12:00:00Z",
    ...overrides,
  };
}

export function makeJob(overrides: Partial<Job> = {}): Job {
  return {
    id: "job-1",
    role_title: "Senior Product Engineer",
    company: "Northwind Studio",
    location: "Remote",
    employment_type: "Full-time",
    status: "saved",
    sort_order: 0,
    skills: ["TypeScript", "React", "PostgreSQL"],
    seniority: "senior",
    years: 5,
    comp_hints: ["$150k–$180k"],
    keywords: ["design systems", "accessibility"],
    created_at: "2026-12-01T09:00:00Z",
    updated_at: "2026-12-01T09:00:00Z",
    ...overrides,
  };
}

export function makeArtifact(overrides: Partial<JobArtifact> = {}): JobArtifact {
  return {
    id: "artifact-1",
    job_id: "job-1",
    kind: "cover_letter",
    type: "cover_letter",
    content: "Dear hiring team, I build accessible design systems with TypeScript and React.",
    gaps: ["Kubernetes (requested, not in your profile)"],
    gaps_detected: ["Kubernetes (requested, not in your profile)"],
    generation_metadata: {},
    version: 1,
    created_at: "2026-12-02T10:00:00Z",
    ...overrides,
  };
}

export function makeJobDetail(overrides: Partial<JobDetail> = {}): JobDetail {
  return {
    ...makeJob(),
    jd_text: "We are hiring a senior product engineer. TypeScript, React, Kubernetes.",
    artifacts: [],
    ...overrides,
  };
}

export function makeOutreach(overrides: Partial<OutreachDraft> = {}): OutreachDraft {
  return {
    id: "outreach-1",
    person_name: "Amara Okafor",
    target_text:
      "Amara leads design at Northwind Studio. She writes about design systems and mentors new designers.",
    goal: "Ask about her design systems work and whether her team is hiring.",
    notes: [
      {
        angle: "shared_context",
        text: "We both care about design systems that stay consistent as teams grow.",
      },
      {
        angle: "specific_compliment",
        text: "Your writing on mentoring new designers was clear and generous.",
      },
      {
        angle: "direct_ask",
        text: "Would you have ten minutes to talk about your design systems work?",
      },
    ],
    follow_ups: [
      { step: 1, text: "Thanks for connecting. No ask yet." },
      { step: 2, text: "Share one specific thought about her recent post." },
      { step: 3, text: "Close the loop politely if there is no reply." },
    ],
    generation_metadata: { generated_by: "ai", claims_validated: true, attempts: 1 },
    created_at: "2026-12-05T09:00:00Z",
    ...overrides,
  };
}

export function makeProfile(overrides: Partial<UserProfile> = {}): UserProfile {
  return {
    id: "profile-1",
    summary: "Product engineer focused on accessible interfaces.",
    skills: ["TypeScript", "React", "Accessibility"],
    experience: [
      {
        title: "Product Engineer",
        company: "Analytical Engines",
        dates: "2022 – present",
        highlights: ["Rebuilt the design system"],
      },
    ],
    education: [{ institution: "State University", degree: "BSc Computer Science", dates: "2016 – 2020" }],
    achievements: ["Reduced bundle size by 40%"],
    linkedin_url: "https://www.linkedin.com/in/robin-demo",
    portfolio_url: "https://robin.example.test",
    created_at: "2026-11-01T09:00:00Z",
    updated_at: "2026-11-01T09:00:00Z",
    ...overrides,
  };
}

export function makeCredential(overrides: Partial<AICredential> = {}): AICredential {
  return {
    id: "credential-1",
    key_hint: "7890",
    rotated_at: "2026-12-01T09:00:00Z",
    ...overrides,
  };
}

export function makeAIConfig(overrides: Partial<AIConfig> = {}): AIConfig {
  return {
    ai_enabled: true,
    provider: "openai",
    model_fast: "gpt-4o-mini",
    model_quality: "gpt-4o",
    base_url: "https://api.openai.com/v1",
    ...overrides,
  };
}

export function makeUsage(overrides: Partial<AIUsageEvent> = {}): AIUsageEvent {
  return {
    id: "usage-1",
    provider: "openai",
    feature: "cover_letter",
    model: "gpt-4o-mini",
    input_tokens: 800,
    output_tokens: 320,
    latency_ms: 1450,
    status: "success",
    error_code: null,
    created_at: "2026-12-02T10:00:00Z",
    ...overrides,
  };
}
