import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { MetricsPoint, RecentRecovery } from "../types";
import { EmptyState } from "./States";

function fmtTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return iso;
  }
}

export function MetricsChart({
  points,
  simulated,
}: {
  points: MetricsPoint[];
  simulated: boolean;
}) {
  if (!points.length) {
    return (
      <EmptyState
        title="No metrics yet"
        description={
          simulated
            ? "Simulated telemetry will appear after the first monitoring tick."
            : "Waiting for Prometheus time-series data."
        }
      />
    );
  }

  const data = points.map((pt) => ({
    ...pt,
    label: fmtTime(pt.ts),
  }));

  return (
    <div className="h-64 w-full rounded-xl border border-slate-800 bg-slate-900/80 p-4">
      <div className="mb-2 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-slate-200">CPU, Memory &amp; Demo Volume (%)</h3>
        {simulated && <span className="text-xs text-amber-300">Simulated telemetry</span>}
      </div>
      <ResponsiveContainer width="100%" height="88%">
        <LineChart data={data}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="label" tick={{ fill: "#94a3b8", fontSize: 11 }} minTickGap={24} />
          <YAxis domain={[0, 100]} tick={{ fill: "#94a3b8", fontSize: 11 }} />
          <Tooltip
            contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", color: "#f8fafc" }}
          />
          <Legend />
          <Line
            type="monotone"
            dataKey="cpu_percent"
            name="CPU %"
            stroke="#38bdf8"
            dot={false}
            strokeWidth={2}
          />
          <Line
            type="monotone"
            dataKey="memory_percent"
            name="Memory %"
            stroke="#a78bfa"
            dot={false}
            strokeWidth={2}
          />
          <Line
            type="monotone"
            dataKey="demo_volume_percent"
            name="Demo Vol %"
            stroke="#fbbf24"
            dot={false}
            strokeWidth={2}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function RecoveryTimesChart({ items }: { items: RecentRecovery[] }) {
  if (!items.length) {
    return (
      <EmptyState
        title="No recoveries recorded yet"
        description="Trigger a service failure to measure real or simulated recovery durations."
      />
    );
  }

  const data = items.map((r) => ({
    label: `#${r.incident_id} ${r.service}`,
    seconds: r.recovery_seconds,
  }));

  return (
    <div className="h-64 w-full rounded-xl border border-slate-800 bg-slate-900/80 p-4">
      <h3 className="mb-2 text-sm font-semibold text-slate-200">Recent Recovery Times (s)</h3>
      <ResponsiveContainer width="100%" height="88%">
        <BarChart data={data}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="label" tick={{ fill: "#94a3b8", fontSize: 11 }} />
          <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
          <Tooltip
            contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", color: "#f8fafc" }}
          />
          <Bar dataKey="seconds" name="Seconds to recover" fill="#34d399" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
