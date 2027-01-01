import { Link } from "react-router-dom";
import type { Incident } from "../types";
import { EmptyState } from "./States";

const STATUS_BADGE: Record<string, string> = {
  recovered: "bg-emerald-500/15 text-emerald-200 border-emerald-500/30",
  resolved: "bg-sky-500/15 text-sky-200 border-sky-500/30",
  remediating: "bg-amber-500/20 text-amber-200 border-amber-500/40",
  open: "bg-amber-500/20 text-amber-200 border-amber-500/40",
  escalated: "bg-rose-500/20 text-rose-200 border-rose-500/40",
  observed: "bg-slate-600/30 text-slate-200 border-slate-500/40",
};

export function IncidentList({ items }: { items: Incident[] }) {
  if (!items.length) {
    return (
      <EmptyState
        title="No incidents yet"
        description="Everything is quiet. Break a service or send an alert to see automated recovery in action."
      />
    );
  }

  return (
    <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/80">
      <table className="min-w-full divide-y divide-slate-800 text-left text-sm">
        <thead className="bg-slate-900 text-xs uppercase tracking-wider text-slate-400">
          <tr>
            <th className="px-4 py-3">ID</th>
            <th className="px-4 py-3">Alert / Service</th>
            <th className="px-4 py-3">Status</th>
            <th className="px-4 py-3">Recovery</th>
            <th className="px-4 py-3">Ticket</th>
            <th className="px-4 py-3">Started</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-800/80">
          {items.map((inc) => (
            <tr key={inc.id} className="hover:bg-slate-800/40">
              <td className="px-4 py-3 font-mono text-xs text-slate-300">
                <Link className="text-sky-300 hover:underline" to={`/incidents/${inc.id}`}>
                  #{inc.id}
                </Link>
              </td>
              <td className="px-4 py-3">
                <div className="font-medium text-slate-100">{inc.alert_name}</div>
                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <span>{inc.service}</span>
                  {inc.simulated && (
                    <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-amber-200">
                      SIM
                    </span>
                  )}
                </div>
              </td>
              <td className="px-4 py-3">
                <span
                  className={`inline-block rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${STATUS_BADGE[inc.status] ?? STATUS_BADGE.observed}`}
                >
                  {inc.status}
                </span>
              </td>
              <td className="px-4 py-3 font-mono text-xs text-slate-300">
                {inc.recovery_seconds !== null ? `${inc.recovery_seconds.toFixed(1)}s` : "—"}
              </td>
              <td className="px-4 py-3 font-mono text-xs">
                {inc.ticket ? (
                  inc.ticket.url ? (
                    <a
                      href={inc.ticket.url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-purple-300 hover:underline"
                    >
                      {inc.ticket.key}
                    </a>
                  ) : (
                    <span className="text-purple-200">
                      {inc.ticket.mock ? `Mock ${inc.ticket.key}` : inc.ticket.key}
                    </span>
                  )
                ) : (
                  <span className="text-slate-500">—</span>
                )}
              </td>
              <td className="px-4 py-3 font-mono text-xs text-slate-400">
                {new Date(inc.started_at).toLocaleTimeString()}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
