import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ConfirmDialog } from "../../components/ConfirmDialog";
import { ErrorState, Loading } from "../../components/States";
import {
  ApiError,
  api,
  type ConnectionDetail as ConnectionDetailData,
  type Tag,
} from "../../lib/api";
import { formatDate, formatTimestamp } from "../../lib/format";

const inputClass =
  "min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100";
const labelClass = "block text-sm font-medium text-slate-700 dark:text-slate-300";
const secondaryButtonClass =
  "inline-flex min-h-11 items-center justify-center rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800";
const primaryButtonClass =
  "inline-flex min-h-11 items-center justify-center rounded-lg bg-brand-600 px-4 text-sm font-medium text-white transition-colors hover:bg-brand-700 disabled:opacity-60";

function displayName(connection: { first_name: string; last_name: string }): string {
  return [connection.first_name, connection.last_name].filter(Boolean).join(" ") || "Connection";
}

export function ConnectionDetail() {
  const { connectionId } = useParams<{ connectionId: string }>();
  const navigate = useNavigate();

  const [detail, setDetail] = useState<ConnectionDetailData | null>(null);
  const [allTags, setAllTags] = useState<Tag[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  // Follow-up form, seeded from the loaded connection.
  const [lastContacted, setLastContacted] = useState("");
  const [nextFollowUp, setNextFollowUp] = useState("");
  const [followUpNote, setFollowUpNote] = useState("");
  const [savingFollowUp, setSavingFollowUp] = useState(false);
  const [savedFlash, setSavedFlash] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  // Tag editor.
  const [tagToAdd, setTagToAdd] = useState("");
  const [tagBusy, setTagBusy] = useState(false);
  const [tagError, setTagError] = useState<string | null>(null);

  // Notes.
  const [noteBody, setNoteBody] = useState("");
  const [noteBusy, setNoteBusy] = useState(false);
  const [noteError, setNoteError] = useState<string | null>(null);

  // Delete.
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const loadRef = useRef<() => Promise<void>>(async () => {});

  const load = async () => {
    if (!connectionId) {
      return;
    }
    setLoading(true);
    try {
      const [loaded, tags] = await Promise.all([
        api.getConnection(connectionId),
        api.listTags().catch(() => [] as Tag[]),
      ]);
      setDetail(loaded);
      setAllTags(tags);
      setLastContacted(loaded.last_contacted_on ?? "");
      setNextFollowUp(loaded.next_follow_up_on ?? "");
      setFollowUpNote(loaded.follow_up_note ?? "");
      setError(null);
    } catch (caught) {
      setError(caught);
    } finally {
      setLoading(false);
    }
  };

  loadRef.current = load;

  useEffect(() => {
    void loadRef.current();
  }, [connectionId]);

  if (loading) {
    return <Loading />;
  }
  if (error !== null || !detail) {
    return (
      <div className="space-y-4">
        <ErrorState error={error ?? new Error("Missing connection")} />
        <div className="flex justify-center">
          <Link to="/app/network" className={secondaryButtonClass}>
            Back to network
          </Link>
        </div>
      </div>
    );
  }

  const name = displayName(detail);
  const role = [detail.position, detail.company].filter(Boolean).join(" · ");
  const usedTagIds = new Set(detail.tags.map((tag) => tag.id));
  const availableTags = allTags.filter((tag) => !usedTagIds.has(tag.id));

  const saveFollowUp = async (event: FormEvent) => {
    event.preventDefault();
    if (!connectionId) {
      return;
    }
    setSavingFollowUp(true);
    setSaveError(null);
    try {
      const updated = await api.patchConnection(connectionId, {
        last_contacted_on: lastContacted || null,
        next_follow_up_on: nextFollowUp || null,
        follow_up_note: followUpNote.trim() || null,
      });
      setDetail(updated);
      setSavedFlash(true);
      window.setTimeout(() => setSavedFlash(false), 2500);
    } catch (caught) {
      setSaveError(
        caught instanceof ApiError ? caught.message : "Could not save. Check your connection and try again.",
      );
    } finally {
      setSavingFollowUp(false);
    }
  };

  const setStatus = async (status: "active" | "archived") => {
    if (!connectionId) {
      return;
    }
    setTagError(null);
    try {
      setDetail(await api.patchConnection(connectionId, { status }));
    } catch (caught) {
      setTagError(
        caught instanceof ApiError ? caught.message : "Could not update. Try again in a moment.",
      );
    }
  };

  const putTags = async (tagIds: string[]) => {
    if (!connectionId) {
      return;
    }
    setTagBusy(true);
    setTagError(null);
    try {
      const updatedTags = await api.setConnectionTags(connectionId, tagIds);
      setDetail((current) => (current ? { ...current, tags: updatedTags } : current));
      setTagToAdd("");
    } catch (caught) {
      setTagError(
        caught instanceof ApiError ? caught.message : "Could not update tags. Try again in a moment.",
      );
    } finally {
      setTagBusy(false);
    }
  };

  const addNote = async (event: FormEvent) => {
    event.preventDefault();
    const body = noteBody.trim();
    if (!connectionId || body.length === 0) {
      return;
    }
    setNoteBusy(true);
    setNoteError(null);
    try {
      const note = await api.addNote(connectionId, body);
      setDetail((current) =>
        current ? { ...current, notes: [...current.notes, note] } : current,
      );
      setNoteBody("");
    } catch (caught) {
      setNoteError(
        caught instanceof ApiError ? caught.message : "Could not add the note. Try again in a moment.",
      );
    } finally {
      setNoteBusy(false);
    }
  };

  const deleteConnection = async () => {
    if (!connectionId) {
      return;
    }
    setDeleteBusy(true);
    setDeleteError(null);
    try {
      await api.deleteConnection(connectionId);
      navigate("/app/network", { replace: true });
    } catch (caught) {
      setDeleteBusy(false);
      setDeleteError(
        caught instanceof ApiError ? caught.message : "Could not delete. Try again in a moment.",
      );
    }
  };

  return (
    <div className="space-y-8">
      <header className="space-y-2">
        <Link
          to="/app/network"
          className="text-sm font-medium text-brand-700 underline hover:text-brand-600 dark:text-brand-100 dark:hover:text-white"
        >
          ← Back to network
        </Link>
        <h1 className="text-3xl font-bold tracking-tight">{name}</h1>
        {role ? <p className="text-slate-600 dark:text-slate-300">{role}</p> : null}
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Connected {formatDate(detail.connected_on) || "date unknown"} ·{" "}
          {detail.linkedin_url ? (
            <a
              href={detail.linkedin_url}
              target="_blank"
              rel="noopener noreferrer"
              className="underline hover:text-slate-900 dark:hover:text-slate-200"
            >
              View on LinkedIn
            </a>
          ) : (
            "No LinkedIn URL recorded"
          )}
        </p>
      </header>

      <section aria-labelledby="follow-up-heading" className="space-y-4">
        <h2 id="follow-up-heading" className="text-lg font-semibold">
          Follow-up
        </h2>
        <form onSubmit={saveFollowUp} className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="last-contacted" className={labelClass}>
                Last contacted
              </label>
              <input
                id="last-contacted"
                type="date"
                value={lastContacted}
                onChange={(event) => setLastContacted(event.target.value)}
                className={`${inputClass} mt-1`}
              />
            </div>
            <div>
              <label htmlFor="next-follow-up" className={labelClass}>
                Next follow-up
              </label>
              <input
                id="next-follow-up"
                type="date"
                value={nextFollowUp}
                onChange={(event) => setNextFollowUp(event.target.value)}
                className={`${inputClass} mt-1`}
              />
            </div>
          </div>
          <div>
            <label htmlFor="follow-up-note" className={labelClass}>
              Why you want to follow up <span className="font-normal text-slate-500 dark:text-slate-400">(shown in reminders, {500 - followUpNote.length} characters left)</span>
            </label>
            <textarea
              id="follow-up-note"
              value={followUpNote}
              maxLength={500}
              rows={3}
              onChange={(event) => setFollowUpNote(event.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            />
          </div>
          {saveError ? (
            <p role="alert" className="text-sm text-red-700 dark:text-red-400">
              {saveError}
            </p>
          ) : null}
          <div className="flex flex-wrap items-center gap-3">
            <button type="submit" disabled={savingFollowUp} className={primaryButtonClass}>
              {savingFollowUp ? "Saving…" : "Save"}
            </button>
            <p aria-live="polite" className="text-sm font-medium text-brand-700 dark:text-brand-100">
              {savedFlash ? "Saved" : ""}
            </p>
          </div>
        </form>

        <div className="flex flex-wrap items-center gap-3">
          {detail.status === "active" ? (
            <button type="button" onClick={() => void setStatus("archived")} className={secondaryButtonClass}>
              Archive
            </button>
          ) : (
            <button type="button" onClick={() => void setStatus("active")} className={secondaryButtonClass}>
              Unarchive
            </button>
          )}
          <span className="text-sm text-slate-500 dark:text-slate-400">
            {detail.status === "active"
              ? "Archiving hides this connection from the default list."
              : "This connection is archived and hidden from the default list."}
          </span>
        </div>
      </section>

      <section aria-labelledby="tags-heading" className="space-y-3">
        <h2 id="tags-heading" className="text-lg font-semibold">
          Tags
        </h2>
        {detail.tags.length > 0 || availableTags.length > 0 ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            {detail.tags.length > 0 ? (
              <ul className="flex flex-wrap gap-2" aria-label="Current tags">
                {detail.tags.map((tag) => (
                  <li
                    key={tag.id}
                    className="flex items-center gap-1 rounded-full bg-brand-50 px-3 py-1 text-sm font-medium text-brand-700 dark:bg-brand-700/25 dark:text-brand-100"
                  >
                    {tag.name}
                    <button
                      type="button"
                      onClick={() => void putTags(detail.tags.filter((t) => t.id !== tag.id).map((t) => t.id))}
                      disabled={tagBusy}
                      aria-label={`Remove tag ${tag.name}`}
                      className="grid size-6 place-items-center rounded-full text-brand-700 hover:bg-brand-100 disabled:opacity-50 dark:text-brand-100 dark:hover:bg-brand-700/40"
                    >
                      <span aria-hidden="true">×</span>
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-slate-600 dark:text-slate-300">No tags yet.</p>
            )}
            {availableTags.length > 0 ? (
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <label htmlFor="tag-add" className="sr-only">
                  Add a tag
                </label>
                <select
                  id="tag-add"
                  value={tagToAdd}
                  onChange={(event) => setTagToAdd(event.target.value)}
                  className={`${inputClass} max-w-56`}
                >
                  <option value="">Add a tag…</option>
                  {availableTags.map((tag) => (
                    <option key={tag.id} value={tag.id}>
                      {tag.name}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={tagToAdd === "" || tagBusy}
                  onClick={() => void putTags([...detail.tags.map((t) => t.id), tagToAdd])}
                  className={secondaryButtonClass}
                >
                  Add
                </button>
              </div>
            ) : null}
            {tagError ? (
              <p role="alert" className="mt-2 text-sm text-red-700 dark:text-red-400">
                {tagError}
              </p>
            ) : null}
          </div>
        ) : (
          <p className="text-sm text-slate-600 dark:text-slate-300">
            No tags yet. Create tags on the network list to group people.
          </p>
        )}
      </section>

      <section aria-labelledby="notes-heading" className="space-y-3">
        <h2 id="notes-heading" className="text-lg font-semibold">
          Notes
        </h2>
        <form onSubmit={addNote} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <label htmlFor="note-body" className={labelClass}>
            Add a note <span className="font-normal text-slate-500 dark:text-slate-400">(private, {2000 - noteBody.length} characters left)</span>
          </label>
          <textarea
            id="note-body"
            value={noteBody}
            maxLength={2000}
            rows={3}
            onChange={(event) => setNoteBody(event.target.value)}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
          />
          {noteError ? (
            <p role="alert" className="text-sm text-red-700 dark:text-red-400">
              {noteError}
            </p>
          ) : null}
          <button type="submit" disabled={noteBody.trim().length === 0 || noteBusy} className={primaryButtonClass}>
            {noteBusy ? "Adding…" : "Add note"}
          </button>
        </form>
        {detail.notes.length > 0 ? (
          <ol className="space-y-3">
            {detail.notes.map((note) => (
              <li
                key={note.id}
                className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
              >
                <p className="whitespace-pre-wrap text-slate-700 dark:text-slate-200">{note.body}</p>
                <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
                  {formatTimestamp(note.created_at)}
                </p>
              </li>
            ))}
          </ol>
        ) : (
          <p className="text-sm text-slate-600 dark:text-slate-300">No notes yet.</p>
        )}
      </section>

      <section aria-labelledby="danger-heading" className="rounded-2xl border border-red-200 p-5 dark:border-red-900/60">
        <h2 id="danger-heading" className="text-lg font-semibold text-red-800 dark:text-red-400">
          Delete connection
        </h2>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
          Removes {name} and all of their notes. This cannot be undone.
        </p>
        <button
          type="button"
          onClick={() => setConfirmingDelete(true)}
          className="mt-3 inline-flex min-h-11 items-center justify-center rounded-lg border border-red-300 bg-white px-4 text-sm font-medium text-red-800 transition-colors hover:bg-red-50 dark:border-red-900/60 dark:bg-slate-900 dark:text-red-400 dark:hover:bg-red-950"
        >
          Delete {name}
        </button>
      </section>

      <ConfirmDialog
        open={confirmingDelete}
        title="Delete this connection?"
        body={`This permanently removes ${name} and all of their notes and tags. This cannot be undone.`}
        confirmationWord="DELETE"
        confirmLabel="Delete connection"
        busy={deleteBusy}
        error={deleteError}
        onConfirm={() => void deleteConnection()}
        onCancel={() => {
          setConfirmingDelete(false);
          setDeleteError(null);
        }}
      />
    </div>
  );
}
