import type {
  AppConfig,
  DemoActionResponse,
  IncidentDetail,
  IncidentListResponse,
  MetricsSeries,
  MetricsSummary,
  ServiceInfo,
  StatsResponse,
} from "../types";

const BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
const ADMIN_TOKEN_KEY = "selfheal_admin_token";
const DEFAULT_TIMEOUT_MS = 15_000;

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export class NetworkError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "NetworkError";
  }
}

export function getAdminToken(): string {
  try {
    return window.sessionStorage.getItem(ADMIN_TOKEN_KEY) ?? "";
  } catch {
    return "";
  }
}

export function setAdminToken(token: string): void {
  try {
    if (token.trim()) {
      window.sessionStorage.setItem(ADMIN_TOKEN_KEY, token.trim());
    } else {
      window.sessionStorage.removeItem(ADMIN_TOKEN_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

interface RequestOptions {
  method?: "GET" | "POST";
  body?: unknown;
  admin?: boolean;
  timeoutMs?: number;
}

async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), opts.timeoutMs ?? DEFAULT_TIMEOUT_MS);
  const headers: Record<string, string> = {};
  if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (opts.admin) {
    const token = getAdminToken();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
  }
  try {
    const resp = await fetch(`${BASE_URL}${path}`, {
      method: opts.method ?? "GET",
      headers,
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      signal: controller.signal,
    });
    if (!resp.ok) {
      let code = `http_${resp.status}`;
      let message = `Request failed (${resp.status})`;
      try {
        const data = (await resp.json()) as {
          error?: { code?: string; message?: string };
        };
        if (data.error?.code) code = data.error.code;
        if (data.error?.message) message = data.error.message;
      } catch {
        // non-JSON error response
      }
      throw new ApiError(resp.status, code, message);
    }
    return (await resp.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new NetworkError("Request timed out.");
    }
    throw new NetworkError(err instanceof Error ? err.message : "Network request failed.");
  } finally {
    window.clearTimeout(timeout);
  }
}

export const api = {
  health: (timeoutMs = 8000) => request<{ status: string }>("/health", { timeoutMs }),
  getConfig: () => request<AppConfig>("/api/v1/config"),
  listServices: () => request<ServiceInfo[]>("/api/v1/services"),
  getMetricsSummary: () => request<MetricsSummary>("/api/v1/metrics/summary"),
  getMetricsSeries: (minutes = 30) =>
    request<MetricsSeries>(`/api/v1/metrics/series?minutes=${minutes}`),
  getStats: () => request<StatsResponse>("/api/v1/stats"),
  listIncidents: (params?: { status?: string; service?: string; limit?: number }) => {
    const sp = new URLSearchParams();
    if (params?.status) sp.set("status", params.status);
    if (params?.service) sp.set("service", params.service);
    if (params?.limit) sp.set("limit", String(params.limit));
    const qs = sp.toString();
    return request<IncidentListResponse>(`/api/v1/incidents${qs ? `?${qs}` : ""}`);
  },
  getIncident: (id: number) => request<IncidentDetail>(`/api/v1/incidents/${id}`),
  resolveIncident: (id: number) =>
    request<IncidentDetail>(`/api/v1/incidents/${id}/resolve`, {
      method: "POST",
      admin: true,
    }),
  restartService: (name: string) =>
    request<{ service: string; incident_id: number | null; status: string }>(
      `/api/v1/services/${encodeURIComponent(name)}/restart`,
      { method: "POST", admin: true },
    ),
  demoBreakService: (name: string) =>
    request<DemoActionResponse>(`/api/v1/demo/services/${encodeURIComponent(name)}/break`, {
      method: "POST",
    }),
  demoBreakPermanently: (name: string) =>
    request<DemoActionResponse>(
      `/api/v1/demo/services/${encodeURIComponent(name)}/break-permanently`,
      { method: "POST" },
    ),
  demoFillDisk: () => request<DemoActionResponse>("/api/v1/demo/disk/fill", { method: "POST" }),
  demoReset: () => request<DemoActionResponse>("/api/v1/demo/reset", { method: "POST" }),
  chaosPermanentFailure: (name: string, enabled: boolean) =>
    request<{ service: string; permanent_failure: boolean }>(
      `/api/v1/admin/chaos/${encodeURIComponent(name)}/permanent-failure`,
      { method: "POST", body: { enabled }, admin: true },
    ),
  chaosFillDisk: () =>
    request<{ status: string; chunks_written: number; usage_percent: number }>(
      "/api/v1/admin/chaos/fill-disk",
      { method: "POST", admin: true },
    ),
};
