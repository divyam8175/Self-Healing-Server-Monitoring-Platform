import type { ServerState } from "../hooks/useServerStatus";

interface WakeUpBannerProps {
  status: ServerState;
  elapsedSec: number;
  onRetry: () => void;
}

export function WakeUpBanner({ status, elapsedSec, onRetry }: WakeUpBannerProps) {
  if (status === "online" || status === "checking") return null;

  if (status === "waking") {
    return (
      <div
        role="status"
        aria-live="polite"
        className="border-b border-amber-500/40 bg-amber-950/60 px-4 py-3 text-sm text-amber-100"
      >
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <span
              className="h-4 w-4 animate-spin rounded-full border-2 border-amber-300 border-t-transparent"
              aria-hidden="true"
            />
            <span>
              Waking up server… Free-tier backend sleeps when idle and can take up to a minute to
              respond ({elapsedSec}s elapsed).
            </span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div
      role="alert"
      aria-live="assertive"
      className="border-b border-rose-500/40 bg-rose-950/70 px-4 py-3 text-sm text-rose-100"
    >
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4">
        <span>Backend server is offline or unreachable after {elapsedSec}s.</span>
        <button
          type="button"
          onClick={onRetry}
          className="rounded-md border border-rose-300/40 bg-rose-900/60 px-3 py-1 text-xs font-semibold hover:bg-rose-800"
        >
          Retry
        </button>
      </div>
    </div>
  );
}
