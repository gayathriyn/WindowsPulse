import type {
  AnomalyList,
  AppSettings,
  BenchmarkList,
  BenchmarkRun,
  Health,
  OverviewData,
  ProcessDetail,
  ProcessList,
  ReliabilityList,
  ReliabilityStatus,
  ReportList,
  ReportMeta,
  SystemInfo,
  TelemetryHistory,
  TelemetryStats,
} from "@/types";

const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
    this.name = "ApiError";
  }
}

function describeError(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== "object") return fallback;
  const detail = (payload as { detail?: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) =>
        typeof item === "object" && item && "msg" in item
          ? String((item as { msg: unknown }).msg)
          : String(item)
      )
      .join("; ");
  }
  return fallback;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    cache: "no-store",
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!response.ok) {
    let payload: unknown = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    throw new ApiError(
      describeError(payload, `Request failed with status ${response.status}.`),
      response.status
    );
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  health: () => request<Health>("/api/health"),
  systemInfo: () => request<SystemInfo>("/api/system/info"),
  overview: () => request<OverviewData>("/api/system/overview"),
  metricsHistory: (hours = 1, limit = 300) =>
    request<TelemetryHistory>(`/api/system/metrics/history?hours=${hours}&limit=${limit}`),
  processes: (params: {
    search?: string;
    sort_by?: string;
    order?: string;
    status?: string;
    limit?: number;
    offset?: number;
  }) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== "") query.set(key, String(value));
    });
    return request<ProcessList>(`/api/processes?${query.toString()}`);
  },
  process: (pid: number) => request<ProcessDetail>(`/api/processes/${pid}`),
  telemetry: (hours: number, limit = 400) =>
    request<TelemetryHistory>(`/api/telemetry/history?hours=${hours}&limit=${limit}`),
  telemetryStats: (hours: number) =>
    request<TelemetryStats>(`/api/telemetry/stats?hours=${hours}`),
  anomalies: (params: { hours?: number; severity?: string; anomaly_type?: string } = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value) query.set(key, String(value));
    });
    return request<AnomalyList>(`/api/anomalies?${query.toString()}`);
  },
  evaluateAnomalies: (force = false) =>
    request<{ evaluated_samples: number; new_anomalies: unknown[]; message: string }>(
      "/api/anomalies/evaluate",
      { method: "POST", body: JSON.stringify({ force }) }
    ),
  reliabilityStatus: () => request<ReliabilityStatus>("/api/reliability/status"),
  reliabilityEvents: (params: {
    severity?: string;
    search?: string;
    start?: string;
    end?: string;
    limit?: number;
    offset?: number;
  }) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value) query.set(key, String(value));
    });
    return request<ReliabilityList>(`/api/reliability/events?${query.toString()}`);
  },
  refreshReliability: () =>
    request<{
      imported: number;
      skipped: number;
      scanned: number;
      platform: { message: string };
      messages: string[];
    }>("/api/reliability/refresh", { method: "POST" }),
  benchmarks: () => request<BenchmarkList>("/api/benchmarks"),
  runBenchmarks: (payload: { tests: string[]; scale: number; label: string }) =>
    request<BenchmarkRun[]>("/api/benchmarks/run", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  reports: () => request<ReportList>("/api/reports"),
  generateReport: (payload: { format: string; title: string; hours: number }) =>
    request<ReportMeta>("/api/reports/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  settings: () => request<AppSettings>("/api/settings"),
  saveSettings: (payload: {
    sampling_interval_seconds?: number;
    retention_hours?: number;
    thresholds?: Record<string, number>;
  }) =>
    request<AppSettings>("/api/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
};
