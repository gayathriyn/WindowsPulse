export interface PlatformSupport {
  platform: string;
  windows_features: boolean;
  event_log: boolean;
  process_termination: boolean;
  message: string;
}

export interface MonitorStatus {
  running: boolean;
  enabled: boolean;
  sampling_interval_seconds: number;
  started_at: string | null;
  last_sample_at: string | null;
  samples_collected: number;
  consecutive_errors: number;
  last_error: string | null;
}

export interface Health {
  status: "ok" | "degraded";
  app: string;
  version: string;
  environment: string;
  platform: PlatformSupport;
  database: { status: "ok" | "error"; message?: string | null };
  monitor: MonitorStatus;
  server_time: string;
}

export interface MetricSample {
  timestamp: string;
  cpu_percent: number | null;
  memory_percent: number | null;
  memory_used_mb: number | null;
  memory_available_mb: number | null;
  disk_percent: number | null;
  disk_read_mb_s: number | null;
  disk_write_mb_s: number | null;
  net_sent_kb_s: number | null;
  net_recv_kb_s: number | null;
  disk_total_gb: number | null;
  disk_free_gb: number | null;
  uptime_seconds: number | null;
  collection_status: string;
  missing_metrics: string[];
}

export interface ProcessInfo {
  pid: number;
  name: string;
  cpu_percent: number | null;
  memory_mb: number | null;
  memory_percent: number | null;
  num_threads: number | null;
  status: string | null;
  started_at: string | null;
  username: string | null;
  exe: string | null;
  access_denied: boolean;
  is_critical: boolean;
}

export interface ProcessList {
  items: ProcessInfo[];
  total: number;
  limit: number;
  offset: number;
  sort_by: string;
  order: string;
  platform: PlatformSupport;
  access_denied_count: number;
}

export interface ProcessDetail {
  process: ProcessInfo;
  notes: string[];
  platform: PlatformSupport;
}

export interface OverviewData {
  sample: MetricSample;
  history: MetricSample[];
  top_cpu: ProcessInfo[];
  top_memory: ProcessInfo[];
  anomalies: Anomaly[];
  reliability_events: ReliabilityEvent[];
  monitor: MonitorStatus;
  platform: PlatformSupport;
  process_count: number;
  access_denied_count: number;
  boot_time: string | null;
}

export interface SystemInfo {
  os: {
    name: string;
    version: string;
    release: string;
    build: string | null;
    display_version: string | null;
    architecture: string;
    hostname: string;
    is_windows: boolean;
  };
  cpu: {
    model: string;
    architecture: string;
    logical_count: number | null;
    physical_count: number | null;
    max_frequency_mhz: number | null;
    current_frequency_mhz: number | null;
  };
  memory: {
    total_gb: number | null;
    available_gb: number | null;
    used_gb: number | null;
    percent: number | null;
    swap_total_gb: number | null;
    swap_used_gb: number | null;
  };
  disks: {
    device: string;
    mountpoint: string;
    filesystem: string;
    total_gb: number | null;
    used_gb: number | null;
    free_gb: number | null;
    percent: number | null;
    accessible: boolean;
    error: string | null;
  }[];
  network: { name: string; addresses: string[]; is_up: boolean; speed_mbps: number | null }[];
  uptime_seconds: number | null;
  boot_time: string | null;
  platform: PlatformSupport;
  collected_at: string;
  warnings: string[];
}

export interface MetricsHistory {
  items: MetricSample[];
  total: number;
  start: string | null;
  end: string | null;
  resolution_seconds: number | null;
}

export interface TelemetryHistory {
  items: {
    timestamp: string;
    cpu_percent: number | null;
    memory_percent: number | null;
    disk_percent: number | null;
    net_total_kb_s: number | null;
    uptime_seconds: number | null;
    collection_status: string | null;
  }[];
  total: number;
  limit: number;
  offset: number;
  hours: number;
  start: string;
  end: string;
}

export interface TelemetryStats {
  sample_count: number;
  start: string | null;
  end: string | null;
  cpu_avg: number | null;
  cpu_max: number | null;
  memory_avg: number | null;
  memory_max: number | null;
  disk_avg: number | null;
  sample_interval_seconds: number | null;
}

export interface Anomaly {
  id: number;
  anomaly_type: string;
  detected_at: string;
  severity: "info" | "warning" | "critical";
  metric: string;
  observed_value: number | null;
  threshold_value: number | null;
  explanation: string;
  recommendation: string;
  sample_count: number;
}

export interface AnomalyList {
  items: Anomaly[];
  total: number;
  limit: number;
  offset: number;
  hours: number;
  active_thresholds: Record<string, number>;
  platform: PlatformSupport;
}

export interface ReliabilityEvent {
  id: number;
  log_name: string;
  record_number: number | null;
  event_id: number;
  source: string;
  timestamp: string;
  severity: "critical" | "error" | "warning" | "information";
  category: string;
  description: string;
  explanation: string | null;
}

export interface ReliabilityList {
  items: ReliabilityEvent[];
  total: number;
  limit: number;
  offset: number;
  platform: PlatformSupport;
  stored_total: number;
  note: string | null;
}

export interface ReliabilityStatus {
  supported: boolean;
  stored_events: number;
  last_import_at: string | null;
  platform: PlatformSupport;
  message: string;
}

export interface BenchmarkRun {
  id: number;
  test_name: string;
  configuration: Record<string, unknown>;
  environment: Record<string, unknown>;
  metrics: Record<string, number | string | boolean | null>;
  started_at: string;
  finished_at: string | null;
  duration_seconds: number | null;
  status: string;
  error_message: string | null;
}

export interface BenchmarkList {
  items: BenchmarkRun[];
  total: number;
  limit: number;
  offset: number;
}

export interface ReportMeta {
  id: number;
  title: string;
  format: string;
  size_bytes: number | null;
  created_at: string;
  summary: Record<string, number | string | null>;
}

export interface ReportList {
  items: ReportMeta[];
  total: number;
}

export interface AppSettings {
  sampling_interval_seconds: number;
  retention_hours: number;
  thresholds: Record<string, number>;
  platform: PlatformSupport;
}
