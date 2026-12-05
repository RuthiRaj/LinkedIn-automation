import { Link } from "react-router-dom";

import { useSession } from "../lib/session";

const NEVER = [
  "Scrape profiles, posts or search results",
  "Automate a browser to act as you",
  "Send connection requests or messages for you",
  "Touch anyone else's data but your own export",
  "Publish anything you have not explicitly approved",
];

const DOES = [
  "Turn your own experience into draft posts",
  "Organise the connections you exported yourself",
  "Remember what you meant to follow up on",
  "Publish only after a two-step confirmation",
];

export function Landing() {
  const { status, me } = useSession();

  return (
    <div className="space-y-14">
      <section className="space-y-6">
        <p className="text-sm font-semibold uppercase tracking-widest text-brand-600 dark:text-brand-500">
          Draft · Organise · Remember
        </p>
        <h1 className="max-w-3xl text-4xl font-bold tracking-tight text-balance sm:text-5xl">
          A copilot for your LinkedIn activity that never acts behind your back.
        </h1>
        <p className="max-w-2xl text-lg text-slate-600 dark:text-slate-300">
          LinkedIn Copilot helps you write better posts and keep track of the conversations you
          care about. Everything it produces is a draft. You read it, you edit it, you approve it.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          {status === "authenticated" && me ? (
            <Link
              to="/app"
              className="rounded-lg bg-brand-600 px-5 py-3 font-semibold text-white shadow-sm hover:bg-brand-700"
            >
              Go to your dashboard
            </Link>
          ) : (
            <Link
              to="/login"
              className="rounded-lg bg-brand-600 px-5 py-3 font-semibold text-white shadow-sm hover:bg-brand-700"
            >
              Sign in with LinkedIn
            </Link>
          )}
          <Link
            to="/privacy"
            className="rounded-lg border border-slate-300 px-5 py-3 font-semibold text-slate-700 hover:bg-white dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-900"
          >
            Read the privacy policy
          </Link>
        </div>
      </section>

      <section aria-labelledby="does-heading" className="grid gap-6 sm:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
          <h2 id="does-heading" className="text-lg font-semibold">
            What it does
          </h2>
          <ul className="mt-4 space-y-2 text-slate-600 dark:text-slate-300">
            {DOES.map((item) => (
              <li key={item} className="flex gap-2">
                <span aria-hidden="true" className="text-brand-600 dark:text-brand-500">
                  ✓
                </span>
                {item}
              </li>
            ))}
          </ul>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-lg font-semibold">What it will never do</h2>
          <ul className="mt-4 space-y-2 text-slate-600 dark:text-slate-300">
            {NEVER.map((item) => (
              <li key={item} className="flex gap-2">
                <span aria-hidden="true" className="text-rose-600 dark:text-rose-400">
                  ✕
                </span>
                {item}
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section aria-labelledby="how-heading" className="space-y-4">
        <h2 id="how-heading" className="text-2xl font-semibold tracking-tight">
          How it works
        </h2>
        <ol className="grid gap-4 sm:grid-cols-3">
          {[
            {
              title: "1. Sign in",
              body: "LinkedIn's official OpenID Connect login. We read your name, photo and email — nothing else.",
            },
            {
              title: "2. Bring your own context",
              body: "Paste your notes, or upload the Connections.csv that LinkedIn lets you export.",
            },
            {
              title: "3. Approve and publish",
              body: "Every post is a draft until you confirm it twice. Publishing uses LinkedIn's official Share API.",
            },
          ].map((step) => (
            <li
              key={step.title}
              className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
            >
              <h3 className="font-semibold">{step.title}</h3>
              <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">{step.body}</p>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
