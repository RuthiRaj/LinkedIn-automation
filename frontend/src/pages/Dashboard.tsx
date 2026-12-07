import { Link } from "react-router-dom";

import { useSession } from "../lib/session";

const quickLinks = [
  {
    to: "/app/import",
    title: "Import your network",
    body: "Upload the Connections.csv you downloaded from LinkedIn. The file is parsed once, then discarded.",
  },
  {
    to: "/app/network",
    title: "Browse your network",
    body: "Everyone you imported, with private notes, tags and follow-up dates.",
  },
  {
    to: "/app/follow-ups",
    title: "See who to follow up with",
    body: "Reminders built from your own dates, tags and notes — always with the reason shown.",
  },
  {
    to: "/app/jobs",
    title: "Track job applications",
    body: "A kanban for every role, with skills extracted from the description and drafts built from your profile.",
  },
  {
    to: "/app/profile",
    title: "Fill in your profile",
    body: "Your factual summary, skills and experience — the only source drafts may draw from.",
  },
  {
    to: "/app/settings",
    title: "Bring your own AI key",
    body: "Add a provider key so drafting can run. It is encrypted and never shown again.",
  },
];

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
        <p className="max-w-2xl text-slate-600 dark:text-slate-300">
          Your network CRM is live: import your connections, keep private notes,
          get follow-up reminders you can verify, and draft job application text
          from your own profile. Publishing to LinkedIn arrives in a later phase.
        </p>
      </header>

      <section aria-labelledby="quick-heading" className="grid gap-4 sm:grid-cols-3">
        <h2 id="quick-heading" className="sr-only">
          Get started
        </h2>
        {quickLinks.map((quickLink) => (
          <Link
            key={quickLink.to}
            to={quickLink.to}
            className="block rounded-xl border border-slate-200 bg-white p-5 transition-colors hover:border-brand-600 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-brand-500"
          >
            <h3 className="font-semibold">{quickLink.title}</h3>
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">{quickLink.body}</p>
          </Link>
        ))}
      </section>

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
          Drafts stay drafts
        </h2>
        <p className="mt-2 max-w-2xl text-slate-600 dark:text-slate-300">
          Every generated cover letter or resume bullet is a draft you copy yourself. When publishing
          arrives, posts will wait for your explicit approval — nothing is sent automatically.
        </p>
      </section>
    </div>
  );
}
