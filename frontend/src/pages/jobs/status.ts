import type { Job } from "../../lib/api";

export type JobStatus = Job["status"];

export const STATUS_ORDER: JobStatus[] = ["saved", "applied", "interview", "offer", "rejected"];

export const STATUS_LABELS: Record<JobStatus, string> = {
  saved: "Saved",
  applied: "Applied",
  interview: "Interview",
  offer: "Offer",
  rejected: "Rejected",
};

export const STATUS_ACCENT: Record<JobStatus, string> = {
  saved: "border-slate-300 dark:border-slate-700",
  applied: "border-brand-400 dark:border-brand-600",
  interview: "border-amber-400 dark:border-amber-600",
  offer: "border-emerald-400 dark:border-emerald-600",
  rejected: "border-rose-400 dark:border-rose-600",
};

export function statusLabel(status: JobStatus): string {
  return STATUS_LABELS[status] ?? status;
}
