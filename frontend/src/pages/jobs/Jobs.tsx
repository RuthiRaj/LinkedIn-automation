import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { ConfirmDialog } from "../../components/ConfirmDialog";
import { EmptyState, ErrorState, Loading } from "../../components/States";
import { api, type Job, type JobCreate } from "../../lib/api";
import { formatDate } from "../../lib/format";
import { statusLabel, STATUS_ACCENT, STATUS_ORDER, type JobStatus } from "./status";

const inputClass =
  "min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100";
const labelClass = "block text-sm font-medium text-slate-700 dark:text-slate-300";

const emptyForm = {
  role_title: "",
  company: "",
  location: "",
  employment_type: "",
  jd_text: "",
  extract: true,
};

export function Jobs() {
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const [movingId, setMovingId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const [deleteTarget, setDeleteTarget] = useState<Job | null>(null);
  const [deleting, setDeleting] = useState(false);

  const loadRef = useRef<() => Promise<void>>(async () => {});

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const page = await api.listJobs({ limit: 200, offset: 0 });
      setJobs(page.items);
      setError(null);
    } catch (caught) {
      setJobs(null);
      setError(caught);
    } finally {
      setLoading(false);
    }
  }, []);

  loadRef.current = load;

  useEffect(() => {
    void loadRef.current();
  }, [load]);

  const byStatus = (status: JobStatus): Job[] =>
    (jobs ?? [])
      .filter((job) => job.status === status)
      .sort((a, b) => a.sort_order - b.sort_order);

  async function handleCreate(event: FormEvent) {
    event.preventDefault();
    if (!form.role_title.trim() || !form.company.trim()) {
      setFormError("A role title and company are required.");
      return;
    }
    const payload: JobCreate = {
      role_title: form.role_title.trim(),
      company: form.company.trim(),
      location: form.location.trim(),
      employment_type: form.employment_type.trim(),
      jd_text: form.jd_text,
      extract: form.extract,
    };
    setSaving(true);
    setFormError(null);
    try {
      await api.createJob(payload);
      setForm(emptyForm);
      setShowForm(false);
      await loadRef.current();
    } catch (caught) {
      setFormError(caught instanceof Error ? caught.message : "Could not save this job.");
    } finally {
      setSaving(false);
    }
  }

  async function handleMove(job: Job, status: JobStatus) {
    if (status === job.status) {
      return;
    }
    setMovingId(job.id);
    setActionError(null);
    try {
      const updated = await api.updateJob(job.id, { status });
      setJobs((previous) =>
        previous ? previous.map((item) => (item.id === job.id ? updated : item)) : previous,
      );
    } catch (caught) {
      setActionError(caught instanceof Error ? caught.message : "Could not move this job.");
    } finally {
      setMovingId(null);
    }
  }

  async function handleDelete() {
    if (!deleteTarget) {
      return;
    }
    setDeleting(true);
    try {
      await api.deleteJob(deleteTarget.id);
      setJobs((previous) => previous?.filter((job) => job.id !== deleteTarget.id) ?? previous);
      setDeleteTarget(null);
    } catch (caught) {
      setActionError(caught instanceof Error ? caught.message : "Could not delete this job.");
    } finally {
      setDeleting(false);
    }
  }

  const total = jobs?.length ?? 0;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-2">
          <h1 className="text-3xl font-bold tracking-tight">Jobs</h1>
          <p className="max-w-2xl text-slate-600 dark:text-slate-300">
            Track each application through your own kanban. Paste a job description to pull out the
            skills it asks for, then draft application text from your saved profile — gaps are shown
            separately, never invented.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/app/profile"
            className="inline-flex min-h-11 items-center justify-center rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            Edit profile
          </Link>
          <button
            type="button"
            onClick={() => {
              setShowForm((value) => !value);
              setFormError(null);
            }}
            aria-expanded={showForm}
            className="inline-flex min-h-11 items-center justify-center rounded-lg bg-brand-600 px-4 text-sm font-medium text-white transition-colors hover:bg-brand-700"
          >
            {showForm ? "Close form" : "New job"}
          </button>
        </div>
      </header>

      {showForm ? (
        <form
          onSubmit={handleCreate}
          className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
          aria-label="Add a job application"
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="job-role" className={labelClass}>
                Role title <span aria-hidden="true">*</span>
              </label>
              <input
                id="job-role"
                required
                value={form.role_title}
                onChange={(event) => setForm({ ...form, role_title: event.target.value })}
                className={`${inputClass} mt-1`}
              />
            </div>
            <div>
              <label htmlFor="job-company" className={labelClass}>
                Company <span aria-hidden="true">*</span>
              </label>
              <input
                id="job-company"
                required
                value={form.company}
                onChange={(event) => setForm({ ...form, company: event.target.value })}
                className={`${inputClass} mt-1`}
              />
            </div>
            <div>
              <label htmlFor="job-location" className={labelClass}>
                Location
              </label>
              <input
                id="job-location"
                value={form.location}
                onChange={(event) => setForm({ ...form, location: event.target.value })}
                className={`${inputClass} mt-1`}
              />
            </div>
            <div>
              <label htmlFor="job-type" className={labelClass}>
                Employment type
              </label>
              <input
                id="job-type"
                placeholder="Full-time, contract…"
                value={form.employment_type}
                onChange={(event) => setForm({ ...form, employment_type: event.target.value })}
                className={`${inputClass} mt-1`}
              />
            </div>
          </div>
          <div>
            <label htmlFor="job-jd" className={labelClass}>
              Job description
            </label>
            <textarea
              id="job-jd"
              rows={5}
              value={form.jd_text}
              onChange={(event) => setForm({ ...form, jd_text: event.target.value })}
              placeholder="Paste the job description here to extract the skills it asks for."
              className={`${inputClass} mt-1`}
            />
          </div>
          <label className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
            <input
              type="checkbox"
              checked={form.extract}
              onChange={(event) => setForm({ ...form, extract: event.target.checked })}
              className="size-4"
            />
            Extract skills and seniority from the description
          </label>
          {formError ? (
            <p role="alert" className="text-sm text-red-700 dark:text-red-400">
              {formError}
            </p>
          ) : null}
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={saving}
              className="inline-flex min-h-11 items-center justify-center rounded-lg bg-brand-600 px-4 text-sm font-medium text-white transition-colors hover:bg-brand-700 disabled:opacity-60"
            >
              {saving ? "Saving…" : "Save job"}
            </button>
          </div>
        </form>
      ) : null}

      {actionError ? (
        <p role="alert" className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300">
          {actionError}
        </p>
      ) : null}

      {loading ? (
        <Loading label="Loading your jobs…" />
      ) : error !== null ? (
        <ErrorState error={error} onRetry={() => void loadRef.current()} />
      ) : total === 0 ? (
        <EmptyState
          title="No job applications yet"
          hint="Add a job and paste its description. You can move it across the kanban as you progress."
          action={
            <button
              type="button"
              onClick={() => setShowForm(true)}
              className="inline-flex min-h-11 items-center justify-center rounded-lg bg-brand-600 px-4 text-sm font-medium text-white transition-colors hover:bg-brand-700"
            >
              Add your first job
            </button>
          }
        />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {STATUS_ORDER.map((status) => {
            const columnJobs = byStatus(status);
            return (
              <section
                key={status}
                aria-label={`${statusLabel(status)} column`}
                className={`rounded-xl border-t-4 bg-slate-50 p-3 dark:bg-slate-900/60 ${STATUS_ACCENT[status]}`}
              >
                <h2 className="flex items-center justify-between text-sm font-semibold text-slate-700 dark:text-slate-200">
                  {statusLabel(status)}
                  <span className="rounded-full bg-white px-2 py-0.5 text-xs font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                    {columnJobs.length}
                  </span>
                </h2>
                <ul className="mt-3 space-y-2">
                  {columnJobs.length === 0 ? (
                    <li className="rounded-lg border border-dashed border-slate-300 p-3 text-center text-xs text-slate-500 dark:border-slate-700 dark:text-slate-400">
                      Nothing here
                    </li>
                  ) : (
                    columnJobs.map((job) => (
                      <li
                        key={job.id}
                        className="rounded-lg border border-slate-200 bg-white p-3 shadow-sm dark:border-slate-800 dark:bg-slate-950"
                      >
                        <Link
                          to={`/app/jobs/${job.id}`}
                          className="font-medium text-slate-900 hover:underline dark:text-slate-100"
                        >
                          {job.role_title}
                        </Link>
                        <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-300">
                          {job.company}
                          {job.location ? ` · ${job.location}` : ""}
                        </p>
                        {job.skills.length > 0 ? (
                          <ul className="mt-2 flex flex-wrap gap-1" aria-label="Required skills">
                            {job.skills.slice(0, 5).map((skill) => (
                              <li
                                key={skill}
                                className="rounded-full bg-brand-50 px-2 py-0.5 text-xs text-brand-700 dark:bg-brand-700/25 dark:text-brand-100"
                              >
                                {skill}
                              </li>
                            ))}
                            {job.skills.length > 5 ? (
                              <li className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                                +{job.skills.length - 5}
                              </li>
                            ) : null}
                          </ul>
                        ) : null}
                        <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                          Saved {formatDate(job.created_at) || "recently"}
                        </p>
                        <div className="mt-2 flex flex-wrap items-center gap-2">
                          <label className="sr-only" htmlFor={`move-${job.id}`}>
                            Move {job.role_title} to another column
                          </label>
                          <select
                            id={`move-${job.id}`}
                            value={job.status}
                            disabled={movingId === job.id}
                            onChange={(event) =>
                              void handleMove(job, event.target.value as JobStatus)
                            }
                            className="min-h-9 rounded-md border border-slate-300 bg-white px-2 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
                          >
                            {STATUS_ORDER.map((option) => (
                              <option key={option} value={option}>
                                {statusLabel(option)}
                              </option>
                            ))}
                          </select>
                          <button
                            type="button"
                            onClick={() => setDeleteTarget(job)}
                            className="min-h-9 rounded-md px-2 text-xs font-medium text-red-700 hover:bg-red-50 dark:text-red-400 dark:hover:bg-red-950/40"
                          >
                            Delete
                          </button>
                        </div>
                      </li>
                    ))
                  )}
                </ul>
              </section>
            );
          })}
        </div>
      )}

      <p aria-live="polite" className="sr-only">
        {total} jobs tracked
      </p>

      <ConfirmDialog
        open={deleteTarget !== null}
        title="Delete this job?"
        body={
          deleteTarget
            ? `This permanently removes "${deleteTarget.role_title}" and every generated draft. It cannot be undone.`
            : ""
        }
        confirmationWord="DELETE"
        confirmLabel="Delete job"
        busy={deleting}
        onConfirm={() => void handleDelete()}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
