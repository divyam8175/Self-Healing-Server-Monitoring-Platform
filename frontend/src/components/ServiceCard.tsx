import type { ServiceInfo } from "../types";

interface ServiceCardProps {
  service: ServiceInfo;
}

export function ServiceCard({ service }: ServiceCardProps) {
  const statusLabel = service.healthy ? "Healthy" : service.permanently_broken ? "Faulty" : "Down";
  const ringClass = service.healthy
    ? "border-emerald-500/30 bg-slate-900/80"
    : "border-rose-500/50 bg-rose-950/25";
  const dotClass = service.healthy ? "bg-emerald-400" : "bg-rose-400";
  const badgeClass = service.healthy
    ? "bg-emerald-500/15 text-emerald-200 border-emerald-500/30"
    : "bg-rose-500/20 text-rose-200 border-rose-500/40";

  return (
    <article className={`rounded-xl border p-4 shadow-sm ${ringClass}`}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-slate-100">{service.name}</h3>
          <p className="mt-0.5 font-mono text-xs text-slate-400">{service.container_name}</p>
        </div>
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${badgeClass}`}
        >
          <span className={`h-2 w-2 rounded-full ${dotClass}`} aria-hidden="true" />
          {statusLabel}
        </span>
      </div>
      <p className="mt-3 text-xs text-slate-300">{service.detail}</p>
      <div className="mt-3 flex items-center justify-between text-xs text-slate-400">
        <span>State: {service.status}</span>
        {service.simulated && (
          <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-amber-200">
            Simulated
          </span>
        )}
      </div>
    </article>
  );
}
