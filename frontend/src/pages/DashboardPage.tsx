import { useCallback } from "react";
import { api } from "../api/client";
import { AdminPanel } from "../components/AdminPanel";
import { DemoControls } from "../components/DemoControls";
import { IncidentList } from "../components/IncidentList";
import { MetricsChart, RecoveryTimesChart } from "../components/MetricsChart";
import { ServiceCard } from "../components/ServiceCard";
import { StatCard } from "../components/StatCard";
import { EmptyState, ErrorState, LoadingState } from "../components/States";
import { usePolling } from "../hooks/usePolling";
import type { AppConfig } from "../types";

interface DashboardPageProps {
  config: AppConfig;
}

export function DashboardPage({ config }: DashboardPageProps) {
  const servicesPoll = usePolling(api.listServices, 4000);
  const summaryPoll = usePolling(api.getMetricsSummary, 5000);
  const seriesPoll = usePolling(() => api.getMetricsSeries(30), 10000);
  const statsPoll = usePolling(api.getStats, 5000);
  const incidentsPoll = usePolling(() => api.listIncidents({ limit: 8 }), 4000);

  const refreshAll = useCallback(() => {
    void servicesPoll.refresh();
    void summaryPoll.refresh();
    void seriesPoll.refresh();
    void statsPoll.refresh();
    void incidentsPoll.refresh();
  }, [incidentsPoll, seriesPoll, servicesPoll, statsPoll, summaryPoll]);

  const services = servicesPoll.data ?? [];
  const summary = summaryPoll.data;
  const stats = statsPoll.data;
  const incidents = incidentsPoll.data?.items ?? [];

  if (servicesPoll.loading && !servicesPoll.data) {
    return <LoadingState message="Loading services and telemetry…" />;
  }

  if (servicesPoll.error && !servicesPoll.data) {
    return <ErrorState message={servicesPoll.error} onRetry={refreshAll} />;
  }

  const fmtPct = (v: number | null | undefined) =>
    v === null || v === undefined ? "—" : `${v.toFixed(1)}%`;

  return (
    <div className="space-y-6">
      {config.simulated ? (
        <DemoControls services={services} onActionDone={refreshAll} />
      ) : (
        <AdminPanel services={services} onActionDone={refreshAll} />
      )}

      <section
        aria-label="Platform metrics summary"
        className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5"
      >
        <StatCard
          label="Services Up"
          value={summary ? `${summary.services_up}/${summary.services_total}` : "—"}
          hint={config.simulated ? "Simulated" : "Live Docker"}
        />
        <StatCard label="CPU Usage" value={fmtPct(summary?.cpu_percent)} />
        <StatCard label="Memory Usage" value={fmtPct(summary?.memory_percent)} />
        <StatCard label="Demo Volume" value={fmtPct(summary?.demo_volume_percent)} />
        <StatCard
          label="Mean Recovery"
          value={
            stats?.mttr_seconds !== null && stats?.mttr_seconds !== undefined
              ? `${stats.mttr_seconds.toFixed(1)}s`
              : "—"
          }
          hint={
            stats?.success_rate !== null && stats?.success_rate !== undefined
              ? `${stats.success_rate}% auto-recovered`
              : "No recoveries yet"
          }
        />
      </section>

      <section aria-label="Monitored services">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-100">Services</h2>
          <span className="text-xs text-slate-400">
            Cooldown: {config.recovery_cooldown_seconds}s · Max attempts:{" "}
            {config.max_recovery_attempts}
          </span>
        </div>
        {services.length ? (
          <div className="grid gap-4 md:grid-cols-3">
            {services.map((svc) => (
              <ServiceCard key={svc.name} service={svc} />
            ))}
          </div>
        ) : (
          <EmptyState
            title="No services configured"
            description="Check MONITORED_SERVICES in your backend environment."
          />
        )}
      </section>

      <section aria-label="Telemetry charts" className="grid gap-4 lg:grid-cols-2">
        <MetricsChart points={seriesPoll.data?.points ?? []} simulated={config.simulated} />
        <RecoveryTimesChart items={stats?.recent_recoveries ?? []} />
      </section>

      <section aria-label="Recent incidents">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-100">Recent Incidents</h2>
          {stats && (
            <span className="text-xs text-slate-400">
              {stats.open_incidents} open · {stats.recovered_incidents} recovered ·{" "}
              {stats.escalated_incidents} escalated · {stats.tickets_created} tickets
            </span>
          )}
        </div>
        <IncidentList items={incidents} />
      </section>
    </div>
  );
}
