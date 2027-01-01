import { useState } from "react";
import { api, getAdminToken, setAdminToken } from "../api/client";
import type { ServiceInfo } from "../types";

interface AdminPanelProps {
  services: ServiceInfo[];
  onActionDone: () => void;
}

export function AdminPanel({ services, onActionDone }: AdminPanelProps) {
  const [token, setToken] = useState(getAdminToken);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const saveToken = () => {
    setAdminToken(token);
    setMsg({ ok: true, text: token.trim() ? "Admin token saved for this tab." : "Token cleared." });
  };

  const run = async (key: string, fn: () => Promise<string>) => {
    setBusy(key);
    setMsg(null);
    try {
      const text = await fn();
      setMsg({ ok: true, text });
      onActionDone();
    } catch (err) {
      setMsg({ ok: false, text: err instanceof Error ? err.message : "Action failed." });
    } finally {
      setBusy(null);
    }
  };

  return (
    <section
      aria-label="Local Docker admin actions"
      className="rounded-xl border border-slate-700 bg-slate-900/70 p-4"
    >
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-100">Admin Actions (Live Docker)</h2>
          <p className="text-xs text-slate-400">
            Enter your ADMIN_TOKEN (stored in sessionStorage only) to run restarts or chaos checks.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="admin-token-input" className="sr-only">
            Admin token
          </label>
          <input
            id="admin-token-input"
            type="password"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="ADMIN_TOKEN"
            className="w-52 rounded-md border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
          />
          <button
            type="button"
            onClick={saveToken}
            className="rounded-md border border-sky-500/40 bg-sky-500/20 px-3 py-1.5 text-xs font-medium text-sky-200 hover:bg-sky-500/30"
          >
            Save
          </button>
          <button
            type="button"
            disabled={busy !== null}
            onClick={() =>
              void run("fill-disk", async () => {
                const res = await api.chaosFillDisk();
                return `Demo volume filled to ${res.usage_percent}% (${res.chunks_written} chunks).`;
              })
            }
            className="rounded-md border border-amber-500/40 bg-amber-500/20 px-3 py-1.5 text-xs font-medium text-amber-200 hover:bg-amber-500/30 disabled:opacity-50"
          >
            Fill Demo Volume
          </button>
        </div>
      </div>

      <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {services.map((svc) => (
          <div
            key={svc.name}
            className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2"
          >
            <span className="text-xs text-slate-200">{svc.name}</span>
            <div className="flex gap-1.5">
              <button
                type="button"
                disabled={busy !== null}
                onClick={() =>
                  void run(`restart-${svc.name}`, async () => {
                    await api.restartService(svc.name);
                    return `Restart processed for ${svc.name}.`;
                  })
                }
                className="rounded border border-sky-500/40 bg-sky-500/15 px-2 py-1 text-[11px] text-sky-200 hover:bg-sky-500/30 disabled:opacity-50"
              >
                Restart
              </button>
              <button
                type="button"
                disabled={busy !== null}
                onClick={() =>
                  void run(`chaos-${svc.name}`, async () => {
                    const next = !svc.permanently_broken;
                    await api.chaosPermanentFailure(svc.name, next);
                    return `Permanent fault ${next ? "enabled" : "cleared"} for ${svc.name}.`;
                  })
                }
                className="rounded border border-rose-500/40 bg-rose-500/15 px-2 py-1 text-[11px] text-rose-200 hover:bg-rose-500/30 disabled:opacity-50"
              >
                {svc.permanently_broken ? "Clear Fault" : "Inject Fault"}
              </button>
            </div>
          </div>
        ))}
      </div>

      {msg && (
        <p className={`mt-2 text-xs ${msg.ok ? "text-emerald-300" : "text-rose-300"}`}>
          {msg.text}
        </p>
      )}
    </section>
  );
}
