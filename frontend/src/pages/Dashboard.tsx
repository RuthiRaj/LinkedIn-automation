import { useSession } from "../lib/session";

export function Dashboard() {
  const { me, config } = useSession();
  if (!me) {
    return null;
  }

  return (
    <div className="space-y-8">
      <header className="space-y-2">
        <h1 className="text-3xl font-bold tracking-tight">
          Welcome{me.user.name ? `, ${me.user.name.split(" ")[0]}` : ""}
        </h1>
        <p className="text-slate-600 dark:text-slate-300">
          This is the Phase 1 shell: sign-in, sessions and account state are live. Drafting,
          connections and publishing arrive in the next phases.
        </p>
      </header>

      <section aria-labelledby="account-heading" className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 id="account-heading" className="text-sm font-semibold text-slate-500 dark:text-slate-400">
            Account
          </h2>
          <p className="mt-2 font-medium">{me.user.name ?? "LinkedIn member"}</p>
          <p className="text-sm text-slate-600 dark:text-slate-300">
            {me.user.email ?? "No email shared by LinkedIn"}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-sm font-semibold text-slate-500 dark:text-slate-400">LinkedIn</h2>
          <p className="mt-2 font-medium">
            {me.linkedin_connected ? "Connected" : "Not connected"}
          </p>
          <p className="text-sm text-slate-600 dark:text-slate-300">
            {config?.publish_enabled
              ? "Publishing is available."
              : "Publishing is not enabled on this deployment yet."}
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-sm font-semibold text-slate-500 dark:text-slate-400">AI drafting</h2>
          <p className="mt-2 font-medium">
            {config?.ai_enabled ? "Bring your own key" : "Not configured here"}
          </p>
          <p className="text-sm text-slate-600 dark:text-slate-300">
            {config?.ai_enabled
              ? "You supply the provider key. It is encrypted and never shown again."
              : "This deployment funds no AI calls. Drafting stays off until a provider is configured."}
          </p>
        </div>
      </section>

      <section
        aria-labelledby="next-heading"
        className="rounded-2xl border border-dashed border-slate-300 p-6 dark:border-slate-700"
      >
        <h2 id="next-heading" className="text-lg font-semibold">
          Nothing to approve yet
        </h2>
        <p className="mt-2 max-w-2xl text-slate-600 dark:text-slate-300">
          When drafting arrives, every generated post will wait here as a draft. You will be able to
          edit it, discard it, or approve it — and only then will it be published to LinkedIn.
        </p>
      </section>
    </div>
  );
}
