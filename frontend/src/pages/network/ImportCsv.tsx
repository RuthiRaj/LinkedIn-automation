import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { ConfirmDialog } from "../../components/ConfirmDialog";
import { EmptyState, ErrorState, Loading } from "../../components/States";
import { ApiError, api, type ImportRecord } from "../../lib/api";
import { formatTimestamp, importSkipReasonText } from "../../lib/format";

const primaryButtonClass =
  "inline-flex min-h-11 items-center justify-center rounded-lg bg-brand-600 px-4 text-sm font-medium text-white transition-colors hover:bg-brand-700 disabled:opacity-60";
const dangerButtonClass =
  "inline-flex min-h-11 items-center justify-center rounded-lg border border-red-300 bg-white px-3 py-2 text-sm font-medium text-red-800 transition-colors hover:bg-red-50 dark:border-red-900/60 dark:bg-slate-900 dark:text-red-400 dark:hover:bg-red-950";

function formatBytes(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${Math.round(bytes / 1024)} kB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** "1 duplicate", "2 duplicates" — counts must read like English. */
function countLabel(count: number, one: string, many = `${one}s`): string {
  return `${count} ${count === 1 ? one : many}`;
}

export function ImportCsv() {
  const [imports, setImports] = useState<ImportRecord[] | null>(null);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState<unknown>(null);

  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [result, setResult] = useState<ImportRecord | null>(null);

  const [deleting, setDeleting] = useState<ImportRecord | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deletedNotice, setDeletedNotice] = useState<string | null>(null);

  const loadRef = useRef<() => Promise<void>>(async () => {});

  const load = useCallback(async () => {
    setListLoading(true);
    try {
      setImports(await api.listImports());
      setListError(null);
    } catch (caught) {
      setListError(caught);
    } finally {
      setListLoading(false);
    }
  }, []);

  loadRef.current = load;

  useEffect(() => {
    void loadRef.current();
  }, [load]);

  const submitUpload = async (event: FormEvent) => {
    event.preventDefault();
    if (!file) {
      return;
    }
    setUploading(true);
    setUploadError(null);
    setResult(null);
    setDeletedNotice(null);
    try {
      const record = await api.importConnections(file);
      setResult(record);
      setFile(null);
      const input = document.getElementById("import-file") as HTMLInputElement | null;
      if (input) {
        input.value = "";
      }
      await loadRef.current();
    } catch (caught) {
      setUploadError(
        caught instanceof ApiError
          ? caught.message
          : "The import could not start. The server may be waking up — try again in a few seconds.",
      );
    } finally {
      setUploading(false);
    }
  };

  const deleteImport = async () => {
    if (!deleting) {
      return;
    }
    setDeleteBusy(true);
    setDeleteError(null);
    try {
      await api.deleteImport(deleting.id);
      setDeletedNotice(
        `Deleted “${deleting.filename}” and the ${countLabel(deleting.imported_count, "connection", "connections")} it created.`,
      );
      setDeleting(null);
      if (result?.id === deleting.id) {
        setResult(null);
      }
      await loadRef.current();
    } catch (caught) {
      setDeleteError(
        caught instanceof ApiError ? caught.message : "Could not delete. Try again in a moment.",
      );
    } finally {
      setDeleteBusy(false);
    }
  };

  return (
    <div className="space-y-8">
      <header className="space-y-2">
        <h1 className="text-3xl font-bold tracking-tight">Import connections</h1>
        <p className="max-w-2xl text-slate-600 dark:text-slate-300">
          Upload the Connections.csv file you downloaded from LinkedIn. The file
          is parsed once and discarded — only counts are kept, never the raw
          export.
        </p>
      </header>

      <section aria-labelledby="upload-heading" className="space-y-3">
        <h2 id="upload-heading" className="text-lg font-semibold">
          Upload
        </h2>
        <form onSubmit={submitUpload} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div>
            <label htmlFor="import-file" className="block text-sm font-medium text-slate-700 dark:text-slate-300">
              Connections.csv
            </label>
            <input
              id="import-file"
              type="file"
              accept=".csv,text/csv"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 file:mr-3 file:rounded-md file:border-0 file:bg-brand-50 file:px-3 file:py-2 file:text-sm file:font-medium file:text-brand-700 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:file:bg-brand-700/25 dark:file:text-brand-100"
            />
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <button type="submit" disabled={!file || uploading} className={primaryButtonClass}>
              {uploading ? "Importing…" : "Import"}
            </button>
            <p aria-live="polite" className="text-sm text-slate-500 dark:text-slate-400">
              {result
                ? `Import finished: ${result.imported_count} imported, ${countLabel(result.duplicate_count, "duplicate")}, ${result.skipped_count} skipped.`
                : ""}
            </p>
          </div>
          {uploadError ? (
            <p role="alert" className="text-sm text-red-700 dark:text-red-400">
              {uploadError}
            </p>
          ) : null}
        </form>

        {result ? (
          <div
            role="status"
            className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
          >
            <h3 className="font-semibold">“{result.filename}” imported</h3>
            <ul className="mt-2 space-y-1 text-sm text-slate-700 dark:text-slate-200">
              <li>{countLabel(result.imported_count, "connection imported", "connections imported")}</li>
              <li>{countLabel(result.duplicate_count, "duplicate skipped", "duplicates skipped")}</li>
              <li>{countLabel(result.skipped_count, "row skipped", "rows skipped")}</li>
              {result.warning_count > 0 ? (
                <li>
                  {countLabel(
                    result.warning_count,
                    "row imported with warnings",
                    "rows imported with warnings",
                  )}
                </li>
              ) : null}
            </ul>
            {result.errors.length > 0 ? (
              <div className="mt-3">
                <h4 className="text-sm font-semibold text-slate-700 dark:text-slate-200">
                  Skipped rows
                </h4>
                <ul className="mt-1 space-y-0.5 text-sm text-slate-600 dark:text-slate-300">
                  {result.errors.map((rowError) => (
                    <li key={`${rowError.row}-${rowError.reason}`}>
                      Row {rowError.row}: {importSkipReasonText(rowError.reason)}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            <p className="mt-3 text-sm text-slate-600 dark:text-slate-300">
              Your network is ready —{" "}
              <Link to="/app/network" className="font-medium text-brand-700 underline dark:text-brand-100">
                open the network list
              </Link>
              .
            </p>
          </div>
        ) : null}

        {deletedNotice ? (
          <p role="status" className="text-sm text-slate-600 dark:text-slate-300">
            {deletedNotice}
          </p>
        ) : null}
      </section>

      <section aria-labelledby="history-heading" className="space-y-3">
        <h2 id="history-heading" className="text-lg font-semibold">
          Previous imports
        </h2>
        {listLoading ? (
          <Loading />
        ) : listError !== null ? (
          <ErrorState error={listError} onRetry={() => void loadRef.current()} />
        ) : (imports?.length ?? 0) === 0 ? (
          <EmptyState
            title="No imports yet"
            hint="Your uploads will be listed here, so you can always see what came from where — and delete an import to remove exactly what it created."
          />
        ) : (
          <ul className="space-y-3">
            {imports?.map((record) => (
              <li
                key={record.id}
                className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
              >
                <div className="min-w-0">
                  <p className="truncate font-medium">{record.filename}</p>
                  <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-300">
                    {record.imported_count} imported ·{" "}
                    {countLabel(record.duplicate_count, "duplicate")} · {record.skipped_count}{" "}
                    skipped · {formatBytes(record.byte_size)}
                  </p>
                  <p className="mt-0.5 text-sm text-slate-500 dark:text-slate-400">
                    {formatTimestamp(record.created_at)}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setDeleting(record);
                    setDeleteError(null);
                  }}
                  className={dangerButtonClass}
                  aria-label={`Delete import ${record.filename} from ${formatTimestamp(record.created_at)}`}
                >
                  Delete import
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <ConfirmDialog
        open={deleting !== null}
        title="Delete this import?"
        body={
          deleting
            ? `Deleting “${deleting.filename}” permanently removes the ${deleting.imported_count} connections it created, along with their notes and tags. Connections from other imports are not affected. This cannot be undone.`
            : ""
        }
        confirmationWord="DELETE"
        confirmLabel="Delete import"
        busy={deleteBusy}
        error={deleteError}
        onConfirm={() => void deleteImport()}
        onCancel={() => {
          setDeleting(null);
          setDeleteError(null);
        }}
      />
    </div>
  );
}
