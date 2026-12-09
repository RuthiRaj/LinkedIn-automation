import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ConfirmDialog } from "../../components/ConfirmDialog";
import { ErrorState, Loading } from "../../components/States";
import {
  api,
  ApiError,
  type JobArtifact,
  type JobDetail as JobDetailData,
  type UserProfile,
} from "../../lib/api";
import { formatDate } from "../../lib/format";
import { statusLabel, STATUS_ORDER, type JobStatus } from "./status";

const inputClass =
  "min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100";
const labelClass = "block text-sm font-medium text-slate-700 dark:text-slate-300";
const secondaryButton =
  "inline-flex min-h-11 items-center justify-center rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800";

const ARTIFACT_TYPES = [
  { value: "cover_letter", label: "Cover letter" },
  { value: "resume_bullets", label: "Resume bullets" },
  { value: "interview_prep", label: "Interview prep" },
] as const;

type ArtifactType = (typeof ARTIFACT_TYPES)[number]["value"];

function metadataString(metadata: Record<string, unknown>, key: string): string | null {
  const value = metadata[key];
  return typeof value === "string" && value ? value : null;
}

export function JobDetail() {
  const { jobId = "" } = useParams();

  const [job, setJob] = useState<JobDetailData | null>(null);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const [jdText, setJdText] = useState("");
  const [savingJd, setSavingJd] = useState(false);
  const [jdMessage, setJdMessage] = useState<string | null>(null);

  const [artifactType, setArtifactType] = useState<ArtifactType>("cover_letter");
  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState<{
    message: string;
    keyMissing: boolean;
  } | null>(null);

  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadRef = useRef<() => Promise<void>>(async () => {});

  const load = useCallback(async () => {
    if (!jobId) {
      return;
    }
    setLoading(true);
    try {
      const detail = await api.getJob(jobId);
      setJob(detail);
      setJdText(detail.jd_text);
      setError(null);
      // The profile is optional here; a failure only hides the nudge.
      api
        .getProfile()
        .then(setProfile)
        .catch(() => setProfile(null));
    } catch (caught) {
      setJob(null);
      setError(caught);
    } finally {
      setLoading(false);
    }
  }, [jobId]);

  loadRef.current = load;

  useEffect(() => {
    void loadRef.current();
  }, [load]);

  async function handleSaveJd() {
    if (!job) {
      return;
    }
    setSavingJd(true);
    setJdMessage(null);
    setActionError(null);
    try {
      await api.updateJob(job.id, { jd_text: jdText, extract: true });
      const detail = await api.getJob(job.id);
      setJob(detail);
      setJdText(detail.jd_text);
      setJdMessage("Saved and re-extracted from the description.");
    } catch (caught) {
      setActionError(caught instanceof Error ? caught.message : "Could not save the description.");
    } finally {
      setSavingJd(false);
    }
  }

  async function handleMove(status: JobStatus) {
    if (!job || status === job.status) {
      return;
    }
    setActionError(null);
    try {
      await api.updateJob(job.id, { status });
      setJob({ ...job, status });
    } catch (caught) {
      setActionError(caught instanceof Error ? caught.message : "Could not move this job.");
    }
  }

  async function handleGenerate() {
    if (!job) {
      return;
    }
    setGenerating(true);
    setGenerateError(null);
    try {
      const artifact = await api.generateArtifact(job.id, { type: artifactType });
      setJob((previous) =>
        previous ? { ...previous, artifacts: [artifact, ...previous.artifacts] } : previous,
      );
    } catch (caught) {
      if (caught instanceof ApiError) {
        if (caught.code === "ai_key_missing") {
          setGenerateError({
            message:
              "Add your AI provider key in Settings before generating AI drafts. The template path can still draft from your profile.",
            keyMissing: true,
          });
        } else if (caught.code === "ai_output_rejected") {
          setGenerateError({
            message:
              "The AI draft made claims your profile does not support, so it was not saved. Add the missing detail to your profile, or try again.",
            keyMissing: false,
          });
        } else if (caught.status === 429) {
          setGenerateError({
            message:
              "You have reached the AI generation limit for now. Please wait a little before generating another draft.",
            keyMissing: false,
          });
        } else {
          setGenerateError({ message: caught.message, keyMissing: false });
        }
      } else {
        setGenerateError({
          message: "Could not generate a draft right now.",
          keyMissing: false,
        });
      }
    } finally {
      setGenerating(false);
    }
  }

  async function handleCopy(artifact: JobArtifact) {
    try {
      await navigator.clipboard.writeText(artifact.content);
      setCopiedId(artifact.id);
      window.setTimeout(() => setCopiedId(null), 2000);
    } catch {
      setCopiedId(null);
    }
  }

  async function handleDelete() {
    if (!job) {
      return;
    }
    setDeleting(true);
    try {
      await api.deleteJob(job.id);
      window.location.assign("/app/jobs");
    } catch (caught) {
      setActionError(caught instanceof Error ? caught.message : "Could not delete this job.");
      setDeleting(false);
    }
  }

  if (loading) {
    return <Loading label="Loading this job…" />;
  }
  if (error !== null || !job) {
    return (
      <div className="space-y-4">
        <ErrorState error={error} onRetry={() => void loadRef.current()} />
        <Link to="/app/jobs" className={secondaryButton}>
          Back to jobs
        </Link>
      </div>
    );
  }

  const profileReady = Boolean(profile && (profile.summary.trim() || profile.skills.length > 0));

  return (
    <div className="space-y-6">
      <nav aria-label="Breadcrumb" className="text-sm text-slate-500 dark:text-slate-400">
        <Link to="/app/jobs" className="underline hover:text-slate-900 dark:hover:text-white">
          Jobs
        </Link>
        <span aria-hidden="true"> / </span>
        <span>{job.role_title}</span>
      </nav>

      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-3xl font-bold tracking-tight">{job.role_title}</h1>
          <p className="text-slate-600 dark:text-slate-300">
            {[job.company, job.location, job.employment_type].filter(Boolean).join(" · ")}
          </p>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Added {formatDate(job.created_at) || "recently"}
            {job.seniority ? ` · ${job.seniority}` : ""}
            {job.years ? ` · ${job.years}+ years` : ""}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor="detail-status">
            Application status
          </label>
          <select
            id="detail-status"
            value={job.status}
            onChange={(event) => void handleMove(event.target.value as JobStatus)}
            className="min-h-11 rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
          >
            {STATUS_ORDER.map((status) => (
              <option key={status} value={status}>
                {statusLabel(status)}
              </option>
            ))}
          </select>
          <button type="button" onClick={() => setDeleteOpen(true)} className={secondaryButton}>
            Delete
          </button>
        </div>
      </header>

      {actionError ? (
        <p role="alert" className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300">
          {actionError}
        </p>
      ) : null}

      {job.skills.length > 0 || job.keywords.length > 0 ? (
        <section aria-label="Extracted from the job description" className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-lg font-semibold">What this role asks for</h2>
          {job.skills.length > 0 ? (
            <div>
              <h3 className="text-sm font-medium text-slate-600 dark:text-slate-300">Skills</h3>
              <ul className="mt-1 flex flex-wrap gap-1.5">
                {job.skills.map((skill) => (
                  <li
                    key={skill}
                    className="rounded-full bg-brand-50 px-2.5 py-0.5 text-xs font-medium text-brand-700 dark:bg-brand-700/25 dark:text-brand-100"
                  >
                    {skill}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {job.keywords.length > 0 ? (
            <div>
              <h3 className="text-sm font-medium text-slate-600 dark:text-slate-300">Keywords</h3>
              <ul className="mt-1 flex flex-wrap gap-1.5">
                {job.keywords.map((keyword) => (
                  <li
                    key={keyword}
                    className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-300"
                  >
                    {keyword}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </section>
      ) : null}

      <section aria-labelledby="jd-heading" className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <h2 id="jd-heading" className="text-lg font-semibold">
          Job description
        </h2>
        <label htmlFor="detail-jd" className={labelClass}>
          Paste or edit the description, then save to re-extract the skills it asks for.
        </label>
        <textarea
          id="detail-jd"
          rows={7}
          value={jdText}
          onChange={(event) => setJdText(event.target.value)}
          className={inputClass}
        />
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => void handleSaveJd()}
            disabled={savingJd}
            className="inline-flex min-h-11 items-center justify-center rounded-lg bg-brand-600 px-4 text-sm font-medium text-white transition-colors hover:bg-brand-700 disabled:opacity-60"
          >
            {savingJd ? "Saving…" : "Save and extract"}
          </button>
          {jdMessage ? (
            <p role="status" className="text-sm text-slate-600 dark:text-slate-300">
              {jdMessage}
            </p>
          ) : null}
        </div>
      </section>

      <section aria-labelledby="generate-heading" className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 id="generate-heading" className="text-lg font-semibold">
              Draft from your profile
            </h2>
            <p className="mt-1 max-w-2xl text-sm text-slate-600 dark:text-slate-300">
              Drafts use only the profile you entered. Anything the role asks for that your profile
              does not support appears under gaps — it is never claimed as experience.
            </p>
          </div>
          <Link to="/app/profile" className={secondaryButton}>
            {profileReady ? "Review profile" : "Set up profile"}
          </Link>
        </div>

        {!profileReady ? (
          <p className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
            Your profile is empty. Add a summary and skills first so drafts have something truthful to
            draw from.
          </p>
        ) : null}

        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label htmlFor="artifact-type" className={labelClass}>
              Draft type
            </label>
            <select
              id="artifact-type"
              value={artifactType}
              onChange={(event) => setArtifactType(event.target.value as ArtifactType)}
              className={`${inputClass} mt-1`}
            >
              {ARTIFACT_TYPES.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            onClick={() => void handleGenerate()}
            disabled={generating}
            className="inline-flex min-h-11 items-center justify-center rounded-lg bg-brand-600 px-4 text-sm font-medium text-white transition-colors hover:bg-brand-700 disabled:opacity-60"
          >
            {generating ? "Generating…" : "Generate draft"}
          </button>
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

      <section aria-labelledby="artifacts-heading" className="space-y-4">
        <h2 id="artifacts-heading" className="text-lg font-semibold">
          Drafts ({job.artifacts.length})
        </h2>
        {job.artifacts.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-slate-300 p-6 text-center text-slate-600 dark:border-slate-700 dark:text-slate-300">
            No drafts yet. Generate one above — every version is kept, nothing is overwritten.
          </p>
        ) : (
          <ul className="space-y-4">
            {job.artifacts.map((artifact) => (
              <li
                key={artifact.id}
                className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-semibold">
                    {ARTIFACT_TYPES.find((option) => option.value === artifact.kind)?.label ??
                      artifact.kind}{" "}
                    <span className="text-sm font-normal text-slate-500 dark:text-slate-400">
                      v{artifact.version}
                    </span>
                  </h3>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => void handleCopy(artifact)}
                      className={secondaryButton}
                    >
                      {copiedId === artifact.id ? "Copied" : "Copy"}
                    </button>
                  </div>
                </div>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  Generated {formatDate(artifact.created_at) || "recently"}
                  {metadataString(artifact.generation_metadata, "generated_by") === "ai"
                    ? " · AI draft, checked against your profile"
                    : ""}
                </p>

                {metadataString(artifact.generation_metadata, "ai_fallback") ? (
                  <p className="mt-2 rounded-lg bg-slate-100 px-3 py-2 text-sm text-slate-700 dark:bg-slate-800 dark:text-slate-200">
                    AI was unavailable, so this draft came from the saved template.{" "}
                    <Link to="/app/settings" className="font-medium underline">
                      Add or check your AI key in Settings
                    </Link>
                    .
                  </p>
                ) : null}

                {artifact.gaps.length > 0 ? (
                  <div className="mt-3 rounded-lg bg-amber-50 p-3 dark:bg-amber-950/40">
                    <h4 className="text-sm font-semibold text-amber-800 dark:text-amber-200">
                      Gaps — requested but not in your profile
                    </h4>
                    <ul className="mt-1 list-inside list-disc text-sm text-amber-800 dark:text-amber-200">
                      {artifact.gaps.map((gap) => (
                        <li key={gap}>{gap}</li>
                      ))}
                    </ul>
                  </div>
                ) : (
                  <p className="mt-3 text-sm text-slate-600 dark:text-slate-300">
                    No gaps detected between this role and your profile.
                  </p>
                )}

                <pre className="mt-3 max-h-96 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-4 text-sm text-slate-800 dark:bg-slate-950 dark:text-slate-200">
                  {artifact.content}
                </pre>
                <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                  This is a draft. Review and edit it yourself — nothing is sent anywhere.
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>

      <ConfirmDialog
        open={deleteOpen}
        title="Delete this job?"
        body={`This permanently removes "${job.role_title}" and every generated draft. It cannot be undone.`}
        confirmationWord="DELETE"
        confirmLabel="Delete job"
        busy={deleting}
        onConfirm={() => void handleDelete()}
        onCancel={() => setDeleteOpen(false)}
      />
    </div>
  );
}
