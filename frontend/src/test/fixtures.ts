/**
 * Fake demo data for component tests. Never a real account's content.
 */

import type {
  Connection,
  ConnectionDetail,
  ImportRecord,
  Tag,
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
