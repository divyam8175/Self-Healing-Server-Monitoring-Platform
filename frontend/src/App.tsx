import { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { api } from "./api/client";
import { ModeBadge } from "./components/ModeBadge";
import { LoadingState } from "./components/States";
import { WakeUpBanner } from "./components/WakeUpBanner";
import { useServerStatus } from "./hooks/useServerStatus";
import { DashboardPage } from "./pages/DashboardPage";
import { IncidentDetailPage } from "./pages/IncidentDetailPage";
import { IncidentsPage } from "./pages/IncidentsPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import type { AppConfig } from "./types";

export default function App() {
  const { status, elapsedSec, retry } = useServerStatus();
  const [config, setConfig] = useState<AppConfig | null>(null);

  useEffect(() => {
    if (status !== "online") return;
    let active = true;
    api
      .getConfig()
      .then((cfg) => {
        if (active) setConfig(cfg);
      })
      .catch(() => {
        // leave config null; UI retries on next status transition
      });
    return () => {
      active = false;
    };
  }, [status]);

  const navClass = ({ isActive }: { isActive: boolean }) =>
    `rounded-md px-3 py-1.5 text-sm font-medium transition ${
      isActive ? "bg-sky-500/20 text-sky-200" : "text-slate-300 hover:bg-slate-800 hover:text-white"
    }`;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <WakeUpBanner status={status} elapsedSec={elapsedSec} onRetry={retry} />

      <header className="border-b border-slate-800 bg-slate-950/95">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-4">
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-lg font-bold tracking-tight text-white">
              Self-Healing Monitor
            </span>
            {config && <ModeBadge simulated={config.simulated} provider={config.provider} />}
          </div>
          <nav aria-label="Primary navigation" className="flex items-center gap-1">
            <NavLink to="/" end className={navClass}>
              Dashboard
            </NavLink>
            <NavLink to="/incidents" className={navClass}>
              Incidents
            </NavLink>
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6">
        {status !== "online" || !config ? (
          <LoadingState
            message={
              status === "waking"
                ? "Waking up server…"
                : status === "offline"
                  ? "Backend unavailable."
                  : "Connecting to backend…"
            }
          />
        ) : (
          <Routes>
            <Route path="/" element={<DashboardPage config={config} />} />
            <Route path="/incidents" element={<IncidentsPage />} />
            <Route path="/incidents/:id" element={<IncidentDetailPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        )}
      </main>
    </div>
  );
}
