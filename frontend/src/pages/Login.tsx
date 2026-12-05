import { Link, useSearchParams } from "react-router-dom";

import { linkedinLoginUrl } from "../lib/api";
import { useSession } from "../lib/session";

const ERRORS: Record<string, string> = {
  user_cancelled_login: "You cancelled the LinkedIn sign-in. Nothing was changed.",
  user_cancelled_authorize: "You cancelled the permission request. Nothing was changed.",
  invalid_state: "That sign-in attempt expired. Please start again.",
  linkedin_not_configured: "LinkedIn sign-in is not configured on this server yet.",
};

export function Login() {
  const { status, me, config } = useSession();
  const [params] = useSearchParams();
  const errorCode = params.get("error");
  const message = errorCode ? (ERRORS[errorCode] ?? "Sign-in failed. Please try again.") : null;
  const configured = config?.linkedin_configured ?? false;

  return (
    <div className="mx-auto max-w-lg space-y-6">
      <h1 className="text-3xl font-bold tracking-tight">Sign in</h1>

      {status === "authenticated" && me ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-5 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-100">
          <p className="font-medium">You are already signed in as {me.user.name ?? "a member"}.</p>
          <Link to="/app" className="mt-2 inline-block font-semibold underline">
            Go to your dashboard
          </Link>
        </div>
      ) : null}

      {message ? (
        <p
          role="alert"
          className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100"
        >
          {message}
        </p>
      ) : null}

      {configured ? (
        <a
          href={linkedinLoginUrl()}
          className="flex w-full items-center justify-center gap-3 rounded-lg bg-[#0a66c2] px-5 py-3 font-semibold text-white shadow-sm hover:bg-[#004182]"
        >
          <span
            aria-hidden="true"
            className="grid size-6 place-items-center rounded bg-white text-sm font-bold text-[#0a66c2]"
          >
            in
          </span>
          Continue with LinkedIn
        </a>
      ) : (
        <p className="rounded-xl border border-slate-200 bg-white p-4 text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">
          LinkedIn sign-in is not configured on this deployment yet.
        </p>
      )}

      <div className="space-y-3 text-sm text-slate-600 dark:text-slate-300">
        <h2 className="font-semibold text-slate-900 dark:text-white">What we ask LinkedIn for</h2>
        <ul className="list-disc space-y-1 pl-5">
          <li>Your name, profile photo, locale and email address (if you have one on file).</li>
          {config?.publish_enabled ? (
            <li>Permission to publish posts you explicitly approve — nothing else.</li>
          ) : (
            <li>Sign-in only. Publishing is not enabled on this deployment.</li>
          )}
        </ul>
        <p>
          We do not receive your connections, your messages, your search history or anyone else's
          data. LinkedIn's own sign-in does not verify your identity; we never claim it does.
        </p>
      </div>

      <p className="text-sm text-slate-500 dark:text-slate-400">
        By signing in you agree to the{" "}
        <Link to="/privacy" className="underline">
          privacy policy
        </Link>
        .
      </p>
    </div>
  );
}
