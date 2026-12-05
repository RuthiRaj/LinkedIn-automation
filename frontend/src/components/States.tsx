/**
 * Shared list states. Every list gets loading, empty, error and rate-limit
 * treatments, and cold-start network failures read as "the server is waking
 * up" rather than an error.
 */

import type { ReactNode } from "react";

import { ApiError } from "../lib/api";

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <p role="status" className="py-8 text-center text-slate-500 dark:text-slate-400">
      {label}
    </p>
  );
}

export function EmptyState({
  title,
  hint,
  action,
}: {
  title: string;
  hint?: string;
  action?: ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-dashed border-slate-300 p-8 text-center dark:border-slate-700">
      <h2 className="text-lg font-semibold">{title}</h2>
      {hint ? (
        <p className="mx-auto mt-2 max-w-md text-slate-600 dark:text-slate-300">{hint}</p>
      ) : null}
      {action ? <div className="mt-4 flex justify-center">{action}</div> : null}
    </div>
  );
}

/**
 * Maps an error to a calm, specific message. A bare `TypeError` from fetch —
 * the usual cold-start hiccup on free hosting — becomes "the server is waking
 * up", never a stack trace or a raw code.
 */
function describe(error: unknown): { title: string; body: string } {
  const wakingUp = {
    title: "The server is waking up",
    body: "This deployment runs on free hosting, so the first request after a pause can fail. Give it a few seconds and try again.",
  };
  if (error instanceof ApiError) {
    if (error.status === 0 || error.code === "network_error") {
      return wakingUp;
    }
    if (error.status === 429) {
      return {
        title: "Taking a short break",
        body: "Too many requests just now. Wait a moment and try again.",
      };
    }
    if (error.status >= 500) {
      return wakingUp;
    }
    if (error.status === 404) {
      return {
        title: "Not found",
        body: "This item does not exist or belongs to another account.",
      };
    }
    if (error.status === 401) {
      return {
        title: "Your session ended",
        body: "Sign in again to keep working with your network.",
      };
    }
    if (error.status === 403) {
      return {
        title: "That action was refused",
        body: error.message || "You are signed in, but the server would not complete this action.",
      };
    }
    return {
      title: "That did not work",
      body: error.message || "Please check the details and try again.",
    };
  }
  // fetch() itself failed: connection refused, offline, DNS — the cold start case.
  return wakingUp;
}

export function ErrorState({
  error,
  onRetry,
}: {
  error: unknown;
  onRetry?: () => void;
}) {
  const { title, body } = describe(error);
  return (
    <div
      role="alert"
      className="rounded-2xl border border-slate-200 bg-white p-8 text-center dark:border-slate-800 dark:bg-slate-900"
    >
      <h2 className="text-lg font-semibold">{title}</h2>
      <p className="mx-auto mt-2 max-w-md text-slate-600 dark:text-slate-300">{body}</p>
      {onRetry ? (
        <div className="mt-4">
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex min-h-11 items-center justify-center rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            Try again
          </button>
        </div>
      ) : null}
    </div>
  );
}
