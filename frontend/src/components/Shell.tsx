import { Link, NavLink, Outlet } from "react-router-dom";

import { useSession } from "../lib/session";

function navClass({ isActive }: { isActive: boolean }): string {
  return [
    "inline-flex min-h-11 items-center whitespace-nowrap rounded-md px-3 py-2 text-sm font-medium transition-colors",
    isActive
      ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white",
  ].join(" ");
}

export function Shell() {
  const { status, me, signOut } = useSession();

  return (
    <div className="flex min-h-screen flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-white focus:px-4 focus:py-2 focus:text-slate-900"
      >
        Skip to content
      </a>

      <header className="border-b border-slate-200 bg-white/80 backdrop-blur dark:border-slate-800 dark:bg-slate-950/80">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-4 px-4 py-3">
          <Link to="/" className="flex items-center gap-2 font-semibold tracking-tight">
            <span
              aria-hidden="true"
              className="grid size-8 place-items-center rounded-lg bg-brand-600 text-sm font-bold text-white"
            >
              LC
            </span>
            <span>LinkedIn Copilot</span>
          </Link>

          <nav aria-label="Main" className="flex flex-wrap items-center gap-1">
            {/* Home and Privacy stay reachable via the logo and footer when
                signed in, so the working nav gets the room on small screens. */}
            {status !== "authenticated" ? (
              <>
                <NavLink to="/" end className={navClass}>
                  Home
                </NavLink>
                <NavLink to="/privacy" className={navClass}>
                  Privacy
                </NavLink>
              </>
            ) : null}
            {status === "authenticated" && me ? (
              <>
                <NavLink to="/app" end className={navClass}>
                  Dashboard
                </NavLink>
                <NavLink to="/app/network" className={navClass}>
                  Network
                </NavLink>
                <NavLink to="/app/jobs" className={navClass}>
                  Jobs
                </NavLink>
                <NavLink to="/app/outreach" className={navClass}>
                  Outreach
                </NavLink>
                <NavLink to="/app/follow-ups" className={navClass}>
                  Follow-ups
                </NavLink>
                <NavLink to="/app/import" className={navClass}>
                  Import
                </NavLink>
                <NavLink to="/app/profile" className={navClass}>
                  Profile
                </NavLink>
                <NavLink to="/app/settings" className={navClass}>
                  Settings
                </NavLink>
                <button
                  type="button"
                  onClick={() => void signOut()}
                  className="inline-flex min-h-11 items-center whitespace-nowrap rounded-md px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
                >
                  Sign out
                </button>
              </>
            ) : (
              <NavLink to="/login" className={navClass}>
                Sign in
              </NavLink>
            )}
          </nav>
        </div>
      </header>

      <main id="main" className="mx-auto w-full max-w-5xl flex-1 px-4 py-10">
        <Outlet />
      </main>

      <footer className="border-t border-slate-200 py-6 text-sm text-slate-500 dark:border-slate-800 dark:text-slate-400">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4">
          <p>Human-in-the-loop. You approve every word before it is published.</p>
          <p>
            Not affiliated with LinkedIn.{" "}
            <Link to="/privacy" className="underline hover:text-slate-900 dark:hover:text-white">
              Privacy
            </Link>
          </p>
        </div>
      </footer>
    </div>
  );
}
