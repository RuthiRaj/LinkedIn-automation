import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { EmptyState, ErrorState, Loading } from "../../components/States";
import { api, type FollowUp, type FollowUpWindow } from "../../lib/api";
import { followUpReasonText, formatDate } from "../../lib/format";

const WINDOW_ORDER: FollowUpWindow[] = ["this_week", "next_7_days", "overdue"];

const WINDOW_META: Record<
  FollowUpWindow,
  { label: string; emptyTitle: string; emptyHint: string }
> = {
  this_week: {
    label: "This week",
    emptyTitle: "Nothing due this week",
    emptyHint: "You are all caught up. Check “Next 7 days” to plan ahead.",
  },
  next_7_days: {
    label: "Next 7 days",
    emptyTitle: "Nothing scheduled",
    emptyHint: "No follow-ups in the next 7 days. Open a connection to set a date.",
  },
  overdue: {
    label: "Overdue",
    emptyTitle: "No overdue follow-ups",
    emptyHint: "Nothing has slipped past its date. Nice.",
  },
};

const tabClass = (selected: boolean): string =>
  [
    "min-h-11 rounded-lg px-4 text-sm font-medium transition-colors",
    selected
      ? "bg-brand-600 text-white"
      : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800",
  ].join(" ");

function FollowUpCard({ followUp }: { followUp: FollowUp }) {
  const { connection, reasons } = followUp;
  const name =
    [connection.first_name, connection.last_name].filter(Boolean).join(" ") || "Unnamed connection";
  const role = [connection.position, connection.company].filter(Boolean).join(" · ");

  return (
    <li className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <Link
          to={`/app/network/${connection.id}`}
          className="font-medium underline-offset-2 hover:underline"
        >
          {name}
        </Link>
        {connection.last_contacted_on ? (
          <span className="text-sm text-slate-500 dark:text-slate-400">
            Last contact {formatDate(connection.last_contacted_on)}
          </span>
        ) : (
          <span className="text-sm text-slate-500 dark:text-slate-400">Never contacted</span>
        )}
      </div>
      {role ? <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-300">{role}</p> : null}
      <ul className="mt-3 space-y-1" aria-label="Why this follow-up">
        {reasons.map((reason, index) => (
          <li key={`${reason.code}-${index}`} className="text-sm text-slate-700 dark:text-slate-200">
            <span aria-hidden="true" className="mr-1.5 text-brand-600 dark:text-brand-100">
              •
            </span>
            {followUpReasonText(reason)}
          </li>
        ))}
      </ul>
    </li>
  );
}

export function FollowUps() {
  const [tab, setTab] = useState<FollowUpWindow>("this_week");
  const [items, setItems] = useState<FollowUp[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const loadRef = useRef<() => Promise<void>>(async () => {});

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const list = await api.followUps(tab);
      setItems(list.items);
      setError(null);
    } catch (caught) {
      setItems(null);
      setError(caught);
    } finally {
      setLoading(false);
    }
  }, [tab]);

  loadRef.current = load;

  useEffect(() => {
    void loadRef.current();
  }, [load]);

  const activeWindow = WINDOW_META[tab];

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-3xl font-bold tracking-tight">Follow-ups</h1>
        <p className="max-w-2xl text-slate-600 dark:text-slate-300">
          Reminders come from the dates, tags and notes you set — not from a
          model. Every suggestion says exactly why it is here.
        </p>
      </header>

      <div role="tablist" aria-label="Follow-up window" className="flex flex-wrap gap-2">
        {WINDOW_ORDER.map((value) => (
          <button
            key={value}
            role="tab"
            type="button"
            aria-selected={tab === value}
            onClick={() => setTab(value)}
            className={tabClass(tab === value)}
          >
            {WINDOW_META[value].label}
          </button>
        ))}
      </div>

      {loading ? (
        <Loading />
      ) : error !== null ? (
        <ErrorState error={error} onRetry={() => void loadRef.current()} />
      ) : (items?.length ?? 0) === 0 ? (
        <EmptyState title={activeWindow.emptyTitle} hint={activeWindow.emptyHint} />
      ) : (
        <ul className="grid gap-3" aria-label={`${activeWindow.label} follow-ups`}>
          {items?.map((followUp) => (
            <FollowUpCard key={followUp.connection.id} followUp={followUp} />
          ))}
        </ul>
      )}
    </div>
  );
}
