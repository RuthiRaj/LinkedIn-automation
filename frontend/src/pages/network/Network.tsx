import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { EmptyState, ErrorState, Loading } from "../../components/States";
import {
  api,
  type Connection,
  type ConnectionSort,
  type ConnectionStatusFilter,
  type Tag,
} from "../../lib/api";
import { formatDate, isDueOnOrBefore } from "../../lib/format";

const PAGE_SIZE = 25;

const SORT_OPTIONS: { value: ConnectionSort; label: string }[] = [
  { value: "name", label: "Name" },
  { value: "company", label: "Company" },
  { value: "last_contacted", label: "Last contacted" },
  { value: "next_follow_up", label: "Next follow-up" },
];

const STATUS_OPTIONS: { value: ConnectionStatusFilter; label: string }[] = [
  { value: "active", label: "Active" },
  { value: "archived", label: "Archived" },
  { value: "all", label: "All" },
];

const inputClass =
  "min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100";
const labelClass = "block text-sm font-medium text-slate-700 dark:text-slate-300";

const selectClass = `${inputClass} pr-8`;

export function Network() {
  const [tags, setTags] = useState<Tag[]>([]);

  const [qInput, setQInput] = useState("");
  const [q, setQ] = useState("");
  const [tag, setTag] = useState("");
  const [status, setStatus] = useState<ConnectionStatusFilter>("active");
  const [sort, setSort] = useState<ConnectionSort>("name");

  const [items, setItems] = useState<Connection[] | null>(null);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<unknown>(null);

  // Search is debounced so typing does not fire a request per keystroke.
  useEffect(() => {
    const timer = setTimeout(() => setQ(qInput.trim()), 300);
    return () => clearTimeout(timer);
  }, [qInput]);

  useEffect(() => {
    api
      .listTags()
      .then(setTags)
      .catch(() => setTags([]));
  }, []);

  const loadRef = useRef<(cursor?: string) => Promise<void>>(async () => {});

  const load = useCallback(
    async (cursor?: string) => {
      if (cursor) {
        setLoadingMore(true);
      } else {
        setLoading(true);
      }
      try {
        const page = await api.listConnections({
          q: q || undefined,
          tag: tag || undefined,
          status,
          sort,
          limit: PAGE_SIZE,
          cursor,
        });
        setItems((previous) =>
          cursor && previous ? [...previous, ...page.items] : page.items,
        );
        setNextCursor(page.next_cursor);
        setError(null);
      } catch (caught) {
        if (!cursor) {
          setItems(null);
        }
        setError(caught);
      } finally {
        setLoading(false);
        setLoadingMore(false);
      }
    },
    [q, tag, status, sort],
  );

  loadRef.current = load;

  useEffect(() => {
    void loadRef.current();
  }, [load]);

  const hasFilters = q !== "" || tag !== "" || status !== "active";
  const hasResults = (items?.length ?? 0) > 0;

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-3xl font-bold tracking-tight">Network</h1>
        <p className="max-w-2xl text-slate-600 dark:text-slate-300">
          Everyone you imported from your Connections.csv, with your notes and
          follow-up reminders. Nothing here leaves the app.
        </p>
      </header>

      <section aria-label="Filters" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <label htmlFor="network-q" className={labelClass}>
            Search
          </label>
          <input
            id="network-q"
            type="search"
            value={qInput}
            onChange={(event) => setQInput(event.target.value)}
            placeholder="Name, company or role"
            className={`${inputClass} mt-1`}
          />
        </div>
        <div>
          <label htmlFor="network-tag" className={labelClass}>
            Tag
          </label>
          <select
            id="network-tag"
            value={tag}
            onChange={(event) => setTag(event.target.value)}
            className={`${selectClass} mt-1`}
          >
            <option value="">All tags</option>
            {tags.map((t) => (
              <option key={t.id} value={t.name}>
                {t.name}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="network-status" className={labelClass}>
            Status
          </label>
          <select
            id="network-status"
            value={status}
            onChange={(event) => setStatus(event.target.value as ConnectionStatusFilter)}
            className={`${selectClass} mt-1`}
          >
            {STATUS_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="network-sort" className={labelClass}>
            Sort by
          </label>
          <select
            id="network-sort"
            value={sort}
            onChange={(event) => setSort(event.target.value as ConnectionSort)}
            className={`${selectClass} mt-1`}
          >
            {SORT_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
      </section>

      {loading ? (
        <Loading />
      ) : error !== null ? (
        <ErrorState error={error} onRetry={() => void loadRef.current()} />
      ) : !hasResults && !hasFilters ? (
        <EmptyState
          title="No connections yet"
          hint="Import the Connections.csv file you downloaded from LinkedIn to start building your network here."
          action={
            <Link
              to="/app/import"
              className="inline-flex min-h-11 items-center justify-center rounded-lg bg-brand-600 px-4 text-sm font-medium text-white transition-colors hover:bg-brand-700"
            >
              Import Connections.csv
            </Link>
          }
        />
      ) : !hasResults ? (
        <EmptyState
          title="No matches"
          hint="Nothing matched these filters. Try a different search or clear them."
          action={
            <button
              type="button"
              onClick={() => {
                setQInput("");
                setQ("");
                setTag("");
                setStatus("active");
                setSort("name");
              }}
              className="inline-flex min-h-11 items-center justify-center rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              Clear filters
            </button>
          }
        />
      ) : (
        <>
          <ul className="grid gap-3">
            {items?.map((connection) => (
              <li key={connection.id}>
                <Link
                  to={`/app/network/${connection.id}`}
                  className="block rounded-xl border border-slate-200 bg-white p-4 transition-colors hover:border-brand-600 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-brand-500"
                >
                  <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                    <span className="font-medium">
                      {[connection.first_name, connection.last_name]
                        .filter(Boolean)
                        .join(" ") || "Unnamed connection"}
                    </span>
                    {connection.status === "archived" ? (
                      <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                        Archived
                      </span>
                    ) : null}
                    {connection.next_follow_up_on ? (
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                          isDueOnOrBefore(connection.next_follow_up_on)
                            ? "bg-brand-100 text-brand-700 dark:bg-brand-700/30 dark:text-brand-100"
                            : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300"
                        }`}
                      >
                        {isDueOnOrBefore(connection.next_follow_up_on)
                          ? `Follow up due ${formatDate(connection.next_follow_up_on)}`
                          : `Follow up ${formatDate(connection.next_follow_up_on)}`}
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                    {[connection.position, connection.company].filter(Boolean).join(" · ") ||
                      "No role or company recorded"}
                  </p>
                  <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
                    Connected {formatDate(connection.connected_on) || "date unknown"} ·{" "}
                    {connection.last_contacted_on
                      ? `Last contact ${formatDate(connection.last_contacted_on)}`
                      : "Never contacted"}
                  </p>
                  {connection.tags.length > 0 ? (
                    <ul className="mt-2 flex flex-wrap gap-1.5" aria-label="Tags">
                      {connection.tags.map((t) => (
                        <li
                          key={t.id}
                          className="rounded-full bg-brand-50 px-2.5 py-0.5 text-xs font-medium text-brand-700 dark:bg-brand-700/25 dark:text-brand-100"
                        >
                          {t.name}
                        </li>
                      ))}
                    </ul>
                  ) : null}
                </Link>
              </li>
            ))}
          </ul>
          {nextCursor ? (
            <div className="flex justify-center">
              <button
                type="button"
                onClick={() => void loadRef.current(nextCursor)}
                disabled={loadingMore}
                className="inline-flex min-h-11 items-center justify-center rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                {loadingMore ? "Loading…" : "Load more"}
              </button>
            </div>
          ) : null}
          <p aria-live="polite" className="sr-only">
            {items?.length ?? 0} connections shown
          </p>
        </>
      )}
    </div>
  );
}
