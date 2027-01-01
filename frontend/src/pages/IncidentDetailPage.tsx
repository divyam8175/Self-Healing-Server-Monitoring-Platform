import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";
import { IncidentTimeline } from "../components/IncidentTimeline";
import { ErrorState, LoadingState } from "../components/States";
import { usePolling } from "../hooks/usePolling";

export function IncidentDetailPage() {
  const { id } = useParams();
  const incidentId = Number(id);
  const validId = Number.isInteger(incidentId) && incidentId > 0;

  const { data, loading, error, refresh } = usePolling(
    () => api.getIncident(incidentId),
    4000,
    validId,
  );

  if (!validId) {
    return <ErrorState message="Invalid incident ID." />;
  }
  if (loading && !data) {
    return <LoadingState message="Loading incident details…" />;
  }
  if (error && !data) {
    return <ErrorState message={error} onRetry={() => void refresh()} />;
  }
  if (!data) return null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link to="/incidents" className="text-xs text-sky-400 hover:underline">
            ← Back to incidents
          </Link>
          <h1 className="mt-1 text-xl font-bold text-slate-100">
            Incident #{data.id}: {data.alert_name}
          </h1>
          <p className="text-sm text-slate-400">
            Service <span className="font-mono text-slate-200">{data.service}</span> · Status{" "}
            <span className="font-semibold capitalize text-slate-200">{data.status}</span>
            {data.simulated && (
              <span className="ml-2 rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-amber-200">
                Simulated
              </span>
            )}
          </p>
        </div>
        <div className="text-right text-xs text-slate-400">
          <div>Attempts: {data.attempts}</div>
          <div>
            Recovery:{" "}
            {data.recovery_seconds !== null ? `${data.recovery_seconds.toFixed(1)}s` : "—"}
          </div>
        </div>
      </div>

      {data.ticket && (
        <section className="rounded-xl border border-purple-500/40 bg-purple-950/20 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-purple-200">
              {data.ticket.mock
                ? `Mock ticket ${data.ticket.key}`
                : `JIRA Ticket ${data.ticket.key}`}
            </h2>
            <div className="flex items-center gap-3 text-xs text-purple-300">
              <span>Summary via: {data.ticket.summary_provider}</span>
              {data.ticket.url && (
                <a
                  href={data.ticket.url}
                  target="_blank"
                  rel="noreferrer"
                  className="underline hover:text-purple-100"
                >
                  Open in JIRA
                </a>
              )}
            </div>
          </div>
          <pre className="mt-3 whitespace-pre-wrap rounded-lg bg-slate-950/60 p-3 font-mono text-xs text-slate-200">
            {data.ticket.summary}
          </pre>
        </section>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <section>
          <h2 className="mb-3 text-base font-semibold text-slate-100">Timeline</h2>
          <IncidentTimeline events={data.events} />
        </section>

        <section>
          <h2 className="mb-3 text-base font-semibold text-slate-100">Recovery Actions</h2>
          {data.actions.length === 0 ? (
            <p className="rounded-xl border border-dashed border-slate-700 p-4 text-xs text-slate-400">
              No automated actions executed for this incident.
            </p>
          ) : (
            <ul className="space-y-3">
              {data.actions.map((action) => (
                <li
                  key={action.id}
                  className="rounded-lg border border-slate-800 bg-slate-900/70 p-3 text-xs"
                >
                  <div className="flex items-center justify-between font-medium text-slate-100">
                    <span>
                      Attempt #{action.attempt_no}: {action.action}
                    </span>
                    <span className={action.verified ? "text-emerald-300" : "text-rose-300"}>
                      {action.verified ? "Verified" : "Unverified"}
                    </span>
                  </div>
                  <div className="mt-1 text-slate-400">
                    Success: {String(action.success)} · Simulated: {String(action.simulated)}
                  </div>
                  {action.error && <div className="mt-1 text-rose-300">Error: {action.error}</div>}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
