export interface AppConfig {
  mode: string;
  provider: string;
  simulated: boolean;
  version: string;
  recovery_cooldown_seconds: number;
  max_recovery_attempts: number;
}

export interface ServiceInfo {
  name: string;
  container_name: string;
  status: string;
  healthy: boolean;
  detail: string;
  last_checked: string;
  simulated: boolean;
  permanently_broken: boolean;
}

export interface MetricsSummary {
  ts: string;
  cpu_percent: number | null;
  memory_percent: number | null;
  disk_percent: number | null;
  demo_volume_percent: number | null;
  services_up: number;
  services_total: number;
  simulated: boolean;
}

export interface MetricsPoint {
  ts: string;
  cpu_percent: number | null;
  memory_percent: number | null;
  disk_percent: number | null;
  demo_volume_percent: number | null;
}

export interface MetricsSeries {
  minutes: number;
  points: MetricsPoint[];
  simulated: boolean;
}

export interface IncidentEvent {
  id: number;
  ts: string;
  kind: string;
  message: string;
  data: Record<string, unknown>;
}

export interface RecoveryAction {
  id: number;
  service: string;
  action: string;
  attempt_no: number;
  started_at: string;
  finished_at: string | null;
  success: boolean;
  verified: boolean;
  error: string | null;
  simulated: boolean;
}

export interface TicketInfo {
  id: number;
  incident_id: number;
  key: string;
  url: string | null;
  mock: boolean;
  summary_provider: string;
  summary: string;
  created_at: string;
}

export interface Incident {
  id: number;
  fingerprint: string;
  alert_name: string;
  service: string;
  severity: string;
  status: string;
  summary: string;
  source: string;
  simulated: boolean;
  started_at: string;
  resolved_at: string | null;
  recovery_seconds: number | null;
  attempts: number;
  labels: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  ticket: TicketInfo | null;
}

export interface IncidentDetail extends Incident {
  events: IncidentEvent[];
  actions: RecoveryAction[];
}

export interface IncidentListResponse {
  items: Incident[];
  total: number;
  limit: number;
  offset: number;
}

export interface RecentRecovery {
  incident_id: number;
  service: string;
  alert_name: string;
  recovery_seconds: number;
  resolved_at: string | null;
  simulated: boolean;
}

export interface StatsResponse {
  total_incidents: number;
  open_incidents: number;
  recovered_incidents: number;
  escalated_incidents: number;
  resolved_incidents: number;
  observed_incidents: number;
  tickets_created: number;
  success_rate: number | null;
  mttr_seconds: number | null;
  recent_recoveries: RecentRecovery[];
  simulated: boolean;
}

export interface DemoActionResponse {
  action: string;
  target: string;
  message: string;
  simulated: boolean;
}
