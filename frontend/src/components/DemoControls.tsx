import { useState } from "react";
import { ApiError, api } from "../api/client";
import type { ServiceInfo } from "../types";

interface DemoControlsProps {
  services: ServiceInfo[];
  onActionDone: () => void;
}

export function DemoControls({ services, onActionDone }: DemoControlsProps) {
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  const run = async (key: string, fn: () => Promise<{ message: string }>) => {
    setBusyKey(key);
    setFeedback(null);
    try {
      const res = await fn();
      setFeedback({ kind: "ok", text: res.message });
      onActionDone();
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) {
        setFeedback({
          kind: "err",
          text: "Rate limit reached. Please wait a minute and try again.",
        });
      } else {
        setFeedback({
          kind: "err",
          text: err instanceof Error ? err.message : "Demo action failed.",
        });
      }
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <section
      aria-label="Demo fault injection controls"
      className="rounded-xl border border-amber-500/35 bg-amber-950/20 p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-amber-200">
            Simulated Fault Controls (DEMO MODE)
          </h2>
          <p className="mt-0.5 text-xs text-slate-300">
            Trigger simulated failures and watch the platform detect, recover, or escalate to a mock
            ticket.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={busyKey !== null}
            onClick={() => void run("disk", () => api.demoFillDisk())}
            className="rounded-lg border border-amber-400/40 bg-amber-600/25 px-3 py-1.5 text-xs font-semibold text-amber-100 hover:bg-amber-600/40 disabled:opacity-50"
          >
            {busyKey === "disk" ? "Filling…" : "Fill Demo Disk"}
          </button>
          <button
            type="button"
            disabled={busyKey !== null}
            onClick={() => void run("reset", () => api.demoReset())}
            className="rounded-lg border border-slate-600 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-700 disabled:opacity-50"
          >
            {busyKey === "reset" ? "Resetting…" : "Reset All"}
          </button>
        </div>
      </div>

      <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {services.map((svc) => (
          <div
            key={svc.name}
            className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-2"
          >
            <span className="text-xs font-medium text-slate-200">{svc.name}</span>
            <div className="flex gap-1.5">
              <button
                type="button"
                disabled={busyKey !== null}
                onClick={() => void run(`break-${svc.name}`, () => api.demoBreakService(svc.name))}
                className="rounded border border-amber-500/40 bg-amber-500/15 px-2 py-1 text-[11px] font-medium text-amber-200 hover:bg-amber-500/30 disabled:opacity-50"
              >
                Break {svc.name}
              </button>
              <button
                type="button"
                disabled={busyKey !== null}
                onClick={() =>
                  void run(`perm-${svc.name}`, () => api.demoBreakPermanently(svc.name))
                }
                className="rounded border border-rose-500/40 bg-rose-500/15 px-2 py-1 text-[11px] font-medium text-rose-200 hover:bg-rose-500/30 disabled:opacity-50"
              >
                Permanent Fail
              </button>
            </div>
          </div>
        ))}
      </div>

      {feedback && (
        <p
          role={feedback.kind === "err" ? "alert" : "status"}
          aria-live="polite"
          className={`mt-3 text-xs ${feedback.kind === "err" ? "text-rose-300" : "text-emerald-300"}`}
        >
          {feedback.text}
        </p>
      )}
    </section>
  );
}
