import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <div className="py-16 text-center">
      <h1 className="text-2xl font-bold text-slate-100">Page not found</h1>
      <p className="mt-2 text-sm text-slate-400">The requested route does not exist.</p>
      <Link
        to="/"
        className="mt-4 inline-block rounded-lg border border-sky-500/40 bg-sky-500/15 px-4 py-2 text-sm text-sky-200 hover:bg-sky-500/30"
      >
        Return to Dashboard
      </Link>
    </div>
  );
}
