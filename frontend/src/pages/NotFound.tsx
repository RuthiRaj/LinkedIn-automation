import { Link } from "react-router-dom";

export function NotFound() {
  return (
    <div className="mx-auto max-w-lg space-y-4 text-center">
      <p className="text-sm font-semibold uppercase tracking-widest text-brand-600 dark:text-brand-500">
        404
      </p>
      <h1 className="text-3xl font-bold tracking-tight">That page does not exist</h1>
      <p className="text-slate-600 dark:text-slate-300">
        The link may be old, or the address may have a typo.
      </p>
      <Link to="/" className="inline-block font-semibold text-brand-600 underline dark:text-brand-500">
        Back to the home page
      </Link>
    </div>
  );
}
