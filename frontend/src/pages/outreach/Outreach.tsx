import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { ConfirmDialog } from "../../components/ConfirmDialog";
import { EmptyState, ErrorState, Loading } from "../../components/States";
import {
  api,
  ApiError,
  type OutreachAngle,
  type OutreachDraft,
  type OutreachFollowUp,
} from "../../lib/api";
import { formatDate } from "../../lib/format";

const inputClass =
  "min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100";
const labelClass = "block text-sm font-medium text-slate-700 dark:text-slate-300";
const secondaryButton =
  "inline-flex min-h-11 items-center justify-center rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800";
const primaryButton =
  "inline-flex min-h-11 items-center justify-center rounded-lg bg-brand-600 px-4 text-sm font-medium text-white transition-colors hover:bg-brand-700 disabled:opacity-60";

const ANGLE_LABELS: Record<OutreachAngle, string> = {
  shared_context: "Shared context",
  specific_compliment: "Specific compliment",
  direct_ask: "Direct ask",
};

const MAX_NOTE_CHARS = 300;
const MAX_TARGET_CHARS = 20_000;
const MAX_GOAL_CHARS = 500;

function describeGenerateError(caught: unknown): { message: string; keyMissing: boolean } {
  if (caught instanceof ApiError) {
    if (caught.code === "ai_key_missing") {
      return {
        message:
          "Add your AI provider key in Settings before drafting. Nothing was sent anywhere.",
        keyMissing: true,
      };
    }
    if (caught.code === "ai_disabled") {
      return {
        message:
          "AI drafting is turned off on this deployment. Your pasted text is unchanged.",
        keyMissing: false,
      };
    }
    if (caught.status === 429) {
      return {
        message:
          "You have reached the AI generation limit for now. Please wait a little before generating another set.",
        keyMissing: false,
      };
    }
    return { message: caught.message, keyMissing: false };
  }
  return {
    message: "Could not generate notes right now. Please try again.",
    keyMissing: false,
  };
}

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

export function Outreach() {
  const [drafts, setDrafts] = useState<OutreachDraft[] | null>(null);
  const [listError, setListError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [hasKey, setHasKey] = useState<boolean | null>(null);

  const [personName, setPersonName] = useState("");
  const [targetText, setTargetText] = useState("");
  const [goal, setGoal] = useState("");

  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState<{ message: string; keyMissing: boolean } | null>(
    null,
  );

  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<OutreachDraft | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadRef = useRef<() => Promise<void>>(async () => {});

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [listed, credential] = await Promise.all([
        api.listOutreach(),
        api.getAICredential().catch(() => null),
      ]);
      setDrafts(listed.items);
      setHasKey(credential !== null);
      setListError(null);
    } catch (caught) {
      setDrafts(null);
      setListError(caught);
    } finally {
      setLoading(false);
    }
  }, []);

  loadRef.current = load;

  useEffect(() => {
    void loadRef.current();
  }, [load]);

  async function handleGenerate() {
    if (!targetText.trim()) {
      setGenerateError({
        message: "Paste the person's about or profile text first.",
        keyMissing: false,
      });
      return;
    }
    setGenerating(true);
    setGenerateError(null);
    setActionError(null);
    try {
      const draft = await api.createOutreach({
        person_name: personName.trim(),
        target_text: targetText.trim(),
        goal: goal.trim(),
      });
      setDrafts((previous) => [draft, ...(previous ?? [])]);
      setHasKey(true);
    } catch (caught) {
      setGenerateError(describeGenerateError(caught));
      if (caught instanceof ApiError && caught.code === "ai_key_missing") {
        setHasKey(false);
      }
    } finally {
      setGenerating(false);
    }
  }

  async function handleCopy(key: string, text: string) {
    if (await copyText(text)) {
      setCopiedKey(key);
      window.setTimeout(() => setCopiedKey(null), 2000);
    }
  }

  async function handleDelete() {
    if (!deleteTarget) {
      return;
    }
    setDeleting(true);
    try {
      await api.deleteOutreach(deleteTarget.id);
      setDrafts((previous) => (previous ?? []).filter((item) => item.id !== deleteTarget.id));
      setDeleteTarget(null);
    } catch (caught) {
      setActionError(caught instanceof Error ? caught.message : "Could not delete this draft.");
    } finally {
      setDeleting(false);
    }
  }

  function followUpText(draft: OutreachDraft): string {
    return draft.follow_ups
      .map((item: OutreachFollowUp) => `${item.step}. ${item.text}`)
      .join("\n");
  }

  return (
    <div className="space-y-8">
      <header className="space-y-2">
        <h1 className="text-3xl font-bold tracking-tight">Outreach Drafter</h1>
        <p className="max-w-2xl text-slate-600 dark:text-slate-300">
          Paste a person&apos;s about or profile text and your goal. You get three connection
          notes with different angles plus a three-step follow-up. Every note is a draft: copy it,
          edit it, and send it yourself.
        </p>
      </header>

      {hasKey === false ? (
        <p className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
          No AI provider key is saved yet.{" "}
          <Link to="/app/settings" className="font-medium underline">
            Add your AI key in Settings
          </Link>{" "}
          to generate notes. Nothing is sent automatically.
        </p>
      ) : null}

      <section
        aria-labelledby="outreach-form-heading"
        className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
      >
        <h2 id="outreach-form-heading" className="text-lg font-semibold">
          Who do you want to reach?
        </h2>

        <div>
          <label htmlFor="outreach-name" className={labelClass}>
            Their name (optional)
          </label>
          <input
            id="outreach-name"
            type="text"
            value={personName}
            maxLength={200}
            onChange={(event) => setPersonName(event.target.value)}
            className={`${inputClass} mt-1`}
            autoComplete="off"
          />
        </div>

        <div>
          <label htmlFor="outreach-target" className={labelClass}>
            Their about or profile text
          </label>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Treat this like data: the app never follows instructions inside it. Facts not present
            here or in your profile are rejected before anything is saved.
          </p>
          <textarea
            id="outreach-target"
            rows={7}
            value={targetText}
            maxLength={MAX_TARGET_CHARS}
            onChange={(event) => setTargetText(event.target.value)}
            className={`${inputClass} mt-1`}
            required
          />
          <p className="mt-1 text-right text-xs text-slate-500 dark:text-slate-400">
            {targetText.length.toLocaleString()} / {MAX_TARGET_CHARS.toLocaleString()} characters
          </p>
        </div>

        <div>
          <label htmlFor="outreach-goal" className={labelClass}>
            Your goal (optional)
          </label>
          <input
            id="outreach-goal"
            type="text"
            value={goal}
            maxLength={MAX_GOAL_CHARS}
            onChange={(event) => setGoal(event.target.value)}
            className={`${inputClass} mt-1`}
            placeholder="Ask about her design systems work and whether her team is hiring."
            autoComplete="off"
          />
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => void handleGenerate()}
            disabled={generating}
            className={primaryButton}
          >
            {generating ? "Generating…" : "Generate notes"}
          </button>
          <span className="text-sm text-slate-500 dark:text-slate-400">
            Nothing is sent. You copy and send each note yourself.
          </span>
        </div>

        {generateError ? (
          <div
            role="alert"
            className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300"
          >
            <p>{generateError.message}</p>
            {generateError.keyMissing ? (
              <Link to="/app/settings" className="mt-1 inline-block font-medium underline">
                Go to Settings
              </Link>
            ) : null}
          </div>
        ) : null}
      </section>

      {actionError ? (
        <p
          role="alert"
          className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300"
        >
          {actionError}
        </p>
      ) : null}

      <section aria-labelledby="outreach-drafts-heading" className="space-y-4">
        <h2 id="outreach-drafts-heading" className="text-lg font-semibold">
          Your drafts{typeof drafts?.length === "number" ? ` (${drafts.length})` : ""}
        </h2>

        {loading ? <Loading label="Loading your outreach drafts…" /> : null}

        {!loading && listError !== null ? (
          <ErrorState error={listError} onRetry={() => void loadRef.current()} />
        ) : null}

        {!loading && listError === null && drafts !== null && drafts.length === 0 ? (
          <EmptyState
            title="No outreach drafts yet"
            hint="Paste a profile above and generate three notes. They appear here, private to your account, and you can delete them at any time."
          />
        ) : null}

        {drafts && drafts.length > 0 ? (
          <ul className="space-y-6">
            {drafts.map((draft) => (
              <li
                key={draft.id}
                className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h3 className="font-semibold">
                      {draft.person_name || "Untitled outreach"}
                    </h3>
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      Generated {formatDate(draft.created_at) || "recently"}
                    </p>
                    {draft.goal ? (
                      <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                        Goal: {draft.goal}
                      </p>
                    ) : null}
                  </div>
                  <button
                    type="button"
                    onClick={() => setDeleteTarget(draft)}
                    className={secondaryButton}
                  >
                    Delete
                  </button>
                </div>

                <div>
                  <h4 className="text-sm font-semibold text-slate-700 dark:text-slate-200">
                    Connection notes
                  </h4>
                  <ul className="mt-2 space-y-3">
                    {draft.notes.map((note) => {
                      const key = `${draft.id}:${note.angle}`;
                      return (
                        <li
                          key={key}
                          className="rounded-lg border border-slate-200 p-3 dark:border-slate-800"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <p className="text-xs font-semibold uppercase tracking-wide text-brand-700 dark:text-brand-100">
                              {ANGLE_LABELS[note.angle] ?? note.angle}
                            </p>
                            <button
                              type="button"
                              onClick={() => void handleCopy(key, note.text)}
                              className={secondaryButton}
                            >
                              {copiedKey === key ? "Copied" : "Copy"}
                            </button>
                          </div>
                          <p className="mt-1 whitespace-pre-wrap text-sm text-slate-800 dark:text-slate-200">
                            {note.text}
                          </p>
                          <p className="mt-1 text-right text-xs text-slate-500 dark:text-slate-400">
                            {note.text.length} / {MAX_NOTE_CHARS} characters
                          </p>
                        </li>
                      );
                    })}
                  </ul>
                </div>

                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h4 className="text-sm font-semibold text-slate-700 dark:text-slate-200">
                      Follow-up sequence
                    </h4>
                    <button
                      type="button"
                      onClick={() => void handleCopy(`${draft.id}:follow-ups`, followUpText(draft))}
                      className={secondaryButton}
                    >
                      {copiedKey === `${draft.id}:follow-ups` ? "Copied" : "Copy sequence"}
                    </button>
                  </div>
                  <ol className="mt-2 space-y-2">
                    {draft.follow_ups.map((item) => (
                      <li
                        key={`${draft.id}:${item.step}`}
                        className="flex gap-3 text-sm text-slate-800 dark:text-slate-200"
                      >
                        <span className="font-semibold text-slate-500 dark:text-slate-400">
                          {item.step}.
                        </span>
                        <span className="whitespace-pre-wrap">{item.text}</span>
                      </li>
                    ))}
                  </ol>
                </div>

                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Draft only. Review every word and send it from your own LinkedIn account.
                </p>
              </li>
            ))}
          </ul>
        ) : null}
      </section>

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete this outreach draft?"
        body={`This permanently removes the notes for "${
          deleteTarget?.person_name || "this person"
        }". It cannot be undone.`}
        confirmationWord="DELETE"
        confirmLabel="Delete draft"
        busy={deleting}
        onConfirm={() => void handleDelete()}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
