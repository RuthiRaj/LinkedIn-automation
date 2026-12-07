import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import { ConfirmDialog } from "../components/ConfirmDialog";
import { EmptyState, ErrorState, Loading } from "../components/States";
import { api, type AIConfig, type AICredential, type AIUsageEvent } from "../lib/api";
import { formatTimestamp } from "../lib/format";

const inputClass =
  "min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100";
const labelClass = "block text-sm font-medium text-slate-700 dark:text-slate-300";
const secondaryButton =
  "inline-flex min-h-11 items-center justify-center rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800";

export function Settings() {
  const [config, setConfig] = useState<AIConfig | null>(null);
  const [credential, setCredential] = useState<AICredential | null>(null);
  const [usage, setUsage] = useState<AIUsageEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const [keyInput, setKeyInput] = useState("");
  const [savingKey, setSavingKey] = useState(false);
  const [keyMessage, setKeyMessage] = useState<string | null>(null);
  const [keyError, setKeyError] = useState<string | null>(null);

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deletingKey, setDeletingKey] = useState(false);

  const loadRef = useRef<() => Promise<void>>(async () => {});

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [aiConfig, aiCredential, aiUsage] = await Promise.all([
        api.getAIConfig(),
        api.getAICredential(),
        api.listAIUsage({ limit: 25 }),
      ]);
      setConfig(aiConfig);
      setCredential(aiCredential);
      setUsage(aiUsage);
      setError(null);
    } catch (caught) {
      setError(caught);
    } finally {
      setLoading(false);
    }
  }, []);

  loadRef.current = load;

  useEffect(() => {
    void loadRef.current();
  }, [load]);

  async function handleSaveKey(event: FormEvent) {
    event.preventDefault();
    if (keyInput.trim().length < 16) {
      setKeyError("That key looks too short. Paste the full key from your AI provider.");
      return;
    }
    setSavingKey(true);
    setKeyError(null);
    setKeyMessage(null);
    try {
      const saved = await api.setAICredential(keyInput.trim());
      setCredential(saved);
      setKeyInput("");
      setKeyMessage("Key saved and encrypted. Only the last four characters are ever shown.");
    } catch (caught) {
      setKeyError(caught instanceof Error ? caught.message : "Could not save the key.");
    } finally {
      setSavingKey(false);
    }
  }

  async function handleDeleteKey() {
    setDeletingKey(true);
    try {
      await api.deleteAICredential();
      setCredential(null);
      setDeleteOpen(false);
      setKeyMessage("Key removed. AI drafting will not run until you add a new one.");
    } catch (caught) {
      setKeyError(caught instanceof Error ? caught.message : "Could not remove the key.");
      setDeleteOpen(false);
    } finally {
      setDeletingKey(false);
    }
  }

  if (loading) {
    return <Loading label="Loading settings…" />;
  }
  if (error !== null) {
    return <ErrorState error={error} onRetry={() => void loadRef.current()} />;
  }

  const aiEnabled = config?.ai_enabled ?? false;

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-3xl font-bold tracking-tight">Settings</h1>
        <p className="max-w-2xl text-slate-600 dark:text-slate-300">
          This deployment does not fund AI calls. You bring your own provider key, it is encrypted at
          rest, and it is never shown again — only the last four characters.
        </p>
      </header>

      <section aria-labelledby="provider-heading" className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <h2 id="provider-heading" className="text-lg font-semibold">
          AI provider
        </h2>
        {aiEnabled ? (
          <dl className="grid gap-3 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-slate-500 dark:text-slate-400">Provider</dt>
              <dd className="font-medium">{config?.provider}</dd>
            </div>
            <div>
              <dt className="text-slate-500 dark:text-slate-400">Base URL</dt>
              <dd className="font-medium break-all">{config?.base_url || "Provider default"}</dd>
            </div>
            <div>
              <dt className="text-slate-500 dark:text-slate-400">Fast model</dt>
              <dd className="font-medium">{config?.model_fast || "—"}</dd>
            </div>
            <div>
              <dt className="text-slate-500 dark:text-slate-400">Quality model</dt>
              <dd className="font-medium">{config?.model_quality || "—"}</dd>
            </div>
          </dl>
        ) : (
          <p className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
            AI drafting is turned off on this deployment until a provider is configured by the operator.
            You can still save a key for when it is enabled.
          </p>
        )}
      </section>

      <section aria-labelledby="key-heading" className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <h2 id="key-heading" className="text-lg font-semibold">
          Your API key
        </h2>

        {credential ? (
          <div className="space-y-3">
            <p className="text-sm text-slate-700 dark:text-slate-300">
              Saved key ends in <span className="font-mono font-semibold">{credential.key_hint}</span>.
              Last updated {formatTimestamp(credential.rotated_at)}.
            </p>
            <div className="flex flex-wrap items-end gap-2">
              <form onSubmit={handleSaveKey} className="flex flex-wrap items-end gap-2">
                <div>
                  <label htmlFor="ai-key-replace" className={labelClass}>
                    Replace key
                  </label>
                  <input
                    id="ai-key-replace"
                    type="password"
                    autoComplete="off"
                    spellCheck={false}
                    value={keyInput}
                    onChange={(event) => setKeyInput(event.target.value)}
                    placeholder="Paste a new key"
                    className={`${inputClass} mt-1 sm:w-80`}
                  />
                </div>
                <button
                  type="submit"
                  disabled={savingKey}
                  className="inline-flex min-h-11 items-center justify-center rounded-lg bg-brand-600 px-4 text-sm font-medium text-white transition-colors hover:bg-brand-700 disabled:opacity-60"
                >
                  {savingKey ? "Saving…" : "Replace"}
                </button>
              </form>
              <button type="button" onClick={() => setDeleteOpen(true)} className={secondaryButton}>
                Remove key
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSaveKey} className="flex flex-wrap items-end gap-2">
            <div className="grow">
              <label htmlFor="ai-key" className={labelClass}>
                API key
              </label>
              <input
                id="ai-key"
                type="password"
                autoComplete="off"
                spellCheck={false}
                required
                minLength={16}
                value={keyInput}
                onChange={(event) => setKeyInput(event.target.value)}
                placeholder="Paste your provider key"
                className={`${inputClass} mt-1`}
              />
            </div>
            <button
              type="submit"
              disabled={savingKey}
              className="inline-flex min-h-11 items-center justify-center rounded-lg bg-brand-600 px-4 text-sm font-medium text-white transition-colors hover:bg-brand-700 disabled:opacity-60"
            >
              {savingKey ? "Saving…" : "Save key"}
            </button>
          </form>
        )}

        {keyError ? (
          <p role="alert" className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300">
            {keyError}
          </p>
        ) : null}
        {keyMessage ? (
          <p role="status" className="rounded-lg bg-emerald-50 px-4 py-3 text-sm text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200">
            {keyMessage}
          </p>
        ) : null}
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Your key is never returned by any endpoint and never displayed after saving. Requests are
          rate limited to protect your provider quota.
        </p>
      </section>

      <section aria-labelledby="usage-heading" className="space-y-3">
        <h2 id="usage-heading" className="text-lg font-semibold">
          Recent AI usage
        </h2>
        {usage.length === 0 ? (
          <EmptyState
            title="No AI calls yet"
            hint="Usage appears here after you generate a draft, so you can see tokens and latency for your own key."
          />
        ) : (
          <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800">
            <table className="w-full min-w-[40rem] border-collapse text-sm">
              <caption className="sr-only">Recent AI usage events</caption>
              <thead className="bg-slate-50 text-left text-slate-600 dark:bg-slate-900 dark:text-slate-300">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">
                    When
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Feature
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Model
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Tokens
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Latency
                  </th>
                  <th scope="col" className="px-3 py-2 font-medium">
                    Status
                  </th>
                </tr>
              </thead>
              <tbody>
                {usage.map((event) => (
                  <tr key={event.id} className="border-t border-slate-200 dark:border-slate-800">
                    <td className="px-3 py-2 whitespace-nowrap">{formatTimestamp(event.created_at)}</td>
                    <td className="px-3 py-2">{event.feature}</td>
                    <td className="px-3 py-2">{event.model}</td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      {event.input_tokens} in / {event.output_tokens} out
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">{event.latency_ms} ms</td>
                    <td className="px-3 py-2">
                      <span
                        className={
                          event.status === "success"
                            ? "rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-200"
                            : "rounded-full bg-red-100 px-2 py-0.5 text-xs font-medium text-red-800 dark:bg-red-950/50 dark:text-red-200"
                        }
                      >
                        {event.status}
                        {event.error_code ? ` (${event.error_code})` : ""}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <ConfirmDialog
        open={deleteOpen}
        title="Remove your API key?"
        body="AI drafting will stop working until you add a key again. Your drafts and jobs are not affected."
        confirmationWord="REMOVE"
        confirmLabel="Remove key"
        busy={deletingKey}
        onConfirm={() => void handleDeleteKey()}
        onCancel={() => setDeleteOpen(false)}
      />
    </div>
  );
}
