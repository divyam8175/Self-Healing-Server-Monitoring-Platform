import type { IncidentEvent } from "../types";
import { EmptyState } from "./States";

const KIND_STYLES: Record<string, { label: string; color: string }> = {
  alert_received: { label: "Alert", color: "bg-amber-500/20 text-amber-200 border-amber-500/40" },
  action_started: { label: "Action", color: "bg-sky-500/20 text-sky-200 border-sky-500/40" },
  action_succeeded: {
    label: "Done",
    color: "bg-emerald-500/20 text-emerald-200 border-emerald-500/40",
  },
  action_failed: { label: "Failed", color: "bg-rose-500/20 text-rose-200 border-rose-500/40" },
  verification_passed: {
    label: "Verified",
    color: "bg-emerald-500/20 text-emerald-200 border-emerald-500/40",
  },
  verification_failed: {
    label: "Unhealthy",
    color: "bg-rose-500/20 text-rose-200 border-rose-500/40",
  },
  cooldown_skip: { label: "Cooldown", color: "bg-slate-600/30 text-slate-200 border-slate-500/40" },
  loop_guard: {
    label: "Loop Guard",
    color: "bg-orange-500/20 text-orange-200 border-orange-500/40",
  },
  escalated: { label: "Escalated", color: "bg-rose-500/25 text-rose-100 border-rose-500/50" },
  ticket_created: {
    label: "Ticket",
    color: "bg-purple-500/20 text-purple-200 border-purple-500/40",
  },
  alert_resolved: {
    label: "Resolved",
    color: "bg-emerald-500/15 text-emerald-200 border-emerald-500/30",
  },
  health_check: { label: "Health", color: "bg-sky-500/15 text-sky-200 border-sky-500/30" },
  note: { label: "Note", color: "bg-slate-700/40 text-slate-200 border-slate-600/40" },
};

export function IncidentTimeline({ events }: { events: IncidentEvent[] }) {
  if (!events.length) {
    return (
      <EmptyState
        title="No timeline events"
        description="Events will appear here as the incident is processed."
      />
    );
  }

  return (
    <ol className="space-y-3" aria-label="Incident timeline">
      {events.map((event) => {
        const style = KIND_STYLES[event.kind] ?? KIND_STYLES.note;
        return (
          <li
            key={event.id}
            className="rounded-lg border border-slate-800 bg-slate-900/70 p-3 text-sm"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span
                className={`rounded-full border px-2 py-0.5 text-xs font-semibold ${style.color}`}
              >
                {style.label}
              </span>
              <time className="font-mono text-xs text-slate-400" dateTime={event.ts}>
                {new Date(event.ts).toLocaleString()}
              </time>
            </div>
            <p className="mt-2 text-slate-200">{event.message}</p>
          </li>
        );
      })}
    </ol>
  );
}
