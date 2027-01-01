import { useState } from "react";
import { api } from "../api/client";
import { IncidentList } from "../components/IncidentList";
import { ErrorState, LoadingState } from "../components/States";
import { usePolling } from "../hooks/usePolling";

export function IncidentsPage() {
  const [statusFilter, setStatusFilter] = useState("");
  const { data, loading, error, refresh } = usePolling(
    () => api.listIncidents({ status: statusFilter || undefined, limit: 100 }),
    5000,
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-bold text-slate-100">Incidents</h1>
        <div className="flex items-center gap-2">
          <label htmlFor="status-filter" className="text-xs text-slate-400">
            Status
          </label>
          <select
            id="status-filter"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100"
          >
            <option value="">All</option>
            <option value="open">Open</option>
            <option value="remediating">Remediating</option>
            <option value="recovered">Recovered</option>
            <option value="escalated">Escalated</option>
            <option value="resolved">Resolved</option>
            <option value="observed">Observed</option>
          </select>
        </div>
      </div>

      {loading && !data && <LoadingState message="Loading incidents…" />}
      {error && !data && <ErrorState message={error} onRetry={() => void refresh()} />}
      {data && <IncidentList items={data.items} />}
    </div>
  );
}
