export function LoadingState({ message = "Loading…" }: { message?: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex items-center justify-center rounded-xl border border-slate-800 bg-slate-900/50 p-8 text-sm text-slate-300"
    >
      <span
        className="mr-3 h-4 w-4 animate-spin rounded-full border-2 border-sky-400 border-t-transparent"
        aria-hidden="true"
      />
      {message}
    </div>
  );
}

export function EmptyState({ title, description }: { title: string; description: string }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-700 bg-slate-900/40 p-8 text-center">
      <h3 className="text-sm font-semibold text-slate-200">{title}</h3>
      <p className="mt-1 text-xs text-slate-400">{description}</p>
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-500/40 bg-rose-950/30 p-4 text-sm text-rose-200"
    >
      <span>{message}</span>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="rounded-md border border-rose-400/40 bg-rose-900/50 px-3 py-1 text-xs font-medium hover:bg-rose-800"
        >
          Retry
        </button>
      )}
    </div>
  );
}
