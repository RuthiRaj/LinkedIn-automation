/**
 * Presentation helpers for API values. Formatting lives here so pages stay
 * declarative and every screen shows dates the same way.
 */

import type { FollowUpReason } from "./api";

/** ISO date or timestamp → "Dec 4, 2026". UTC so a date never shifts a day. */
export function formatDate(value: string | null | undefined): string {
  if (!value) {
    return "";
  }
  const date = new Date(`${value.slice(0, 10)}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  return new Intl.DateTimeFormat("en-US", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(date);
}

/** ISO timestamp → the viewer's local "Dec 4, 2026, 12:00 PM". */
export function formatTimestamp(value: string | null | undefined): string {
  if (!value) {
    return "";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  return new Intl.DateTimeFormat("en-US", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

/** Today as an ISO date string, matching the API's `YYYY-MM-DD` dates. */
export function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

/** True when a `YYYY-MM-DD` follow-up date is today or earlier. */
export function isDueOnOrBefore(isoDate: string, today = todayIso()): boolean {
  return isoDate.slice(0, 10) <= today;
}

/**
 * Reason codes are computed by the backend from stored fields only; this is
 * their one human wording. Unknown codes fall back to the stored detail.
 */
export function followUpReasonText(reason: FollowUpReason): string {
  switch (reason.code) {
    case "follow_up_overdue": {
      const due = formatDate(reason.detail);
      const days = reason.days ?? 0;
      return days === 1 ? `Overdue by 1 day (due ${due})` : `Overdue by ${days} days (due ${due})`;
    }
    case "follow_up_due":
      return `Follow up due ${formatDate(reason.detail)}`;
    case "never_contacted":
      return "Never contacted since connecting";
    case "stale_contact": {
      const days = reason.days ?? 0;
      return days === 1 ? "No contact in 1 day" : `No contact in ${days} days`;
    }
    case "tagged":
      return `Tagged: ${reason.detail ?? ""}`;
    case "note":
      return reason.detail ? `You noted: “${reason.detail}”` : "You left yourself a note";
    case "in_window":
      return "In this week’s follow-up window";
    default:
      return reason.detail ?? "Suggested follow-up";
  }
}

/** Row-level import skip reasons → human phrases. Never show raw codes. */
export function importSkipReasonText(reason: string): string {
  switch (reason) {
    case "name_too_long":
      return "name is too long";
    case "missing_name":
      return "name is missing";
    case "invalid_row":
      return "row could not be read";
    default:
      return "row was skipped";
  }
}
