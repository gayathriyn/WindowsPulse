"use client";

import { useMemo, useState } from "react";
import {
  Activity,
  Cpu,
  HardDrive,
  MemoryStick,
  Network,
  Pause,
  Play,
  RefreshCw,
  Timer,
} from "lucide-react";

import { SERIES_COLORS, TrendChart, type ChartPoint } from "@/components/charts";
import {
  Badge,
  Button,
  Card,
  ErrorState,
  InfoBanner,
  LoadingPanel,
  Meter,
  PageIntro,
  PanelHeader,
  Skeleton,
  StatCard,
} from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import {
  formatKbps,
  formatMBtoGB,
  formatNumber,
  formatPercent,
  formatTime,
  formatUptime,
  toneForPercent,
} from "@/lib/format";
import type { MetricSample, MetricsHistory } from "@/types";

interface CurrentMetrics {
  sample: MetricSample;
  source: "live" | "last_stored";
  platform: { windows_features: boolean; message: string; platform: string };
}

function points(history: MetricsHistory | null, live: MetricSample | null): ChartPoint[] {
  const merged = [...(history?.items ?? [])];
  if (
    live &&
    (!merged.length ||
      new Date(live.timestamp).getTime() - new Date(merged[merged.length - 1].timestamp).getTime() > 900)
  ) {
    merged.push(live);
  }
  return merged.map((item) => ({
    time: formatTime(item.timestamp),
    cpu: item.cpu_percent,
    memory: item.memory_percent,
    disk: item.disk_percent,
    sent: item.net_sent_kb_s,
    received: item.net_recv_kb_s,
    read: item.disk_read_mb_s,
    write: item.disk_write_mb_s,
  }));
}

export default function PerformancePage() {
  const [paused, setPaused] = useState(false);
  const current = useApi<CurrentMetrics>("/api/system/metrics", {
    intervalMs: 2000,
    enabled: !paused,
  });
  const history = useApi<MetricsHistory>("/api/system/metrics/history?hours=1&limit=300", {
    intervalMs: 5000,
    enabled: !paused,
  });

  const chart = useMemo(
    () => points(history.data, current.data?.sample ?? null),
    [history.data, current.data]
  );

  const refreshAll = () => {
    current.refresh();
    history.refresh();
  };

  const sample = current.data?.sample ?? null;
  const error = current.error ?? history.error;

  const missing = sample?.missing_metrics ?? [];
  const netTotal =
    sample && (sample.net_sent_kb_s !== null || sample.net_recv_kb_s !== null)
      ? (sample.net_sent_kb_s ?? 0) + (sample.net_recv_kb_s ?? 0)
      : null;

  return (
    <div className="space-y-5">
      <PageIntro
        title="Performance monitor"
        description="Live CPU, memory, disk and network measurements, sampled every two seconds by the background engine and stored for history."
        action={
          <div className="flex items-center gap-2">
            <span className="hidden text-[11px] text-muted sm:inline">
              {paused
                ? "Polling paused"
                : current.lastUpdated
                  ? `Updated ${formatTime(current.lastUpdated.toISOString())}`
                  : "Connecting"}
            </span>
            <Button size="sm" onClick={() => setPaused((value) => !value)}>
              {paused ? <Play size={13} /> : <Pause size={13} />}
              {paused ? "Resume" : "Pause"}
            </Button>
            <Button size="sm" onClick={refreshAll} disabled={current.refreshing || paused}>
              <RefreshCw
                size={13}
                className={current.refreshing || history.refreshing ? "animate-spin" : ""}
              />
              Refresh
            </Button>
          </div>
        }
      />

      {error ? (
        <InfoBanner tone="danger">
          A collection request failed: {error} The last good values stay visible.
        </InfoBanner>
      ) : null}

      {missing.length ? (
        <InfoBanner tone="warning">
          This sample is partial. Missing: {missing.slice(0, 5).join("; ")}
          {missing.length > 5 ? "…" : ""}. A rate metric needs a previous counter reading,
          so it is empty on the first sample.
        </InfoBanner>
      ) : null}

      {!sample ? (
        <div className="grid gap-4 xl:grid-cols-3">
          <Card className="xl:col-span-2">
            <LoadingPanel rows={6} />
          </Card>
          <Card>
            <LoadingPanel rows={6} />
          </Card>
        </div>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label="CPU"
              value={formatNumber(sample.cpu_percent)}
              unit="%"
              hint={`Source: ${current.data?.source === "live" ? "live psutil sample" : "last stored sample"}`}
              icon={Cpu}
              tone={toneForPercent(sample.cpu_percent)}
            >
              <div className="mt-3">
                <Meter value={sample.cpu_percent} tone={toneForPercent(sample.cpu_percent)} />
              </div>
            </StatCard>
            <StatCard
              label="Memory"
              value={formatNumber(sample.memory_percent)}
              unit="%"
              hint={`${formatMBtoGB(sample.memory_used_mb)} used · ${formatMBtoGB(sample.memory_available_mb)} free`}
              icon={MemoryStick}
              tone={toneForPercent(sample.memory_percent)}
            >
              <div className="mt-3">
                <Meter value={sample.memory_percent} tone={toneForPercent(sample.memory_percent)} />
              </div>
            </StatCard>
            <StatCard
              label="Disk"
              value={formatNumber(sample.disk_percent)}
              unit="%"
              hint={`${formatNumber(sample.disk_free_gb)} GB free`}
              icon={HardDrive}
              tone={toneForPercent(sample.disk_percent)}
            >
              <div className="mt-3">
                <Meter value={sample.disk_percent} tone={toneForPercent(sample.disk_percent)} />
              </div>
            </StatCard>
            <StatCard
              label="Network"
              value={netTotal === null ? "—" : formatKbps(netTotal)}
              hint={`↑ ${formatKbps(sample.net_sent_kb_s)} · ↓ ${formatKbps(sample.net_recv_kb_s)}`}
              icon={Network}
              tone="info"
            >
              <div className="mt-3 flex items-center justify-between font-mono text-[10px] text-muted">
                <span>Read {sample.disk_read_mb_s ?? "—"} MB/s</span>
                <span>Write {sample.disk_write_mb_s ?? "—"} MB/s</span>
              </div>
            </StatCard>
          </div>

          <div className="grid gap-4 xl:grid-cols-2">
            <Card>
              <PanelHeader
                title="CPU and memory"
                subtitle="Stored samples from the last hour, plus the live reading"
                icon={Activity}
                action={
                  <Badge tone={sample.collection_status === "ok" ? "success" : "warning"}>
                    {sample.collection_status}
                  </Badge>
                }
              />
              <div className="p-4 sm:p-5">
                <TrendChart
                  data={chart}
                  series={[
                    { key: "cpu", label: "CPU %", color: SERIES_COLORS.cpu },
                    { key: "memory", label: "Memory %", color: SERIES_COLORS.memory },
                  ]}
                  height={250}
                  domain={[0, 100]}
                />
              </div>
            </Card>

            <Card>
              <PanelHeader
                title="Disk activity"
                subtitle="System volume utilization and I/O rate"
                icon={HardDrive}
              />
              <div className="p-4 sm:p-5">
                <TrendChart
                  data={chart}
                  series={[
                    { key: "disk", label: "Disk used %", color: SERIES_COLORS.disk },
                    { key: "read", label: "Read MB/s", color: SERIES_COLORS.sent },
                    { key: "write", label: "Write MB/s", color: SERIES_COLORS.received },
                  ]}
                  height={250}
                />
                <p className="mt-2 text-[10px] text-muted">
                  Read and write rates share the axis and are not percentages.
                </p>
              </div>
            </Card>
          </div>

          <Card>
            <PanelHeader
              title="Network throughput"
              subtitle="Bytes sent and received per second, calculated from cumulative counters"
              icon={Network}
            />
            <div className="p-4 sm:p-5">
              <TrendChart
                data={chart}
                series={[
                  { key: "sent", label: "Sent KB/s", color: SERIES_COLORS.sent },
                  { key: "received", label: "Received KB/s", color: SERIES_COLORS.received },
                ]}
                height={230}
                unit=" KB/s"
              />
            </div>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <PanelHeader title="Current reading" icon={Timer} subtitle="Live values" />
              <dl className="divide-y divide-border text-xs">
                {[
                  ["Timestamp", formatTime(sample.timestamp)],
                  ["CPU", formatPercent(sample.cpu_percent)],
                  ["Memory used", formatMBtoGB(sample.memory_used_mb)],
                  ["Memory available", formatMBtoGB(sample.memory_available_mb)],
                  ["Disk read", `${formatNumber(sample.disk_read_mb_s, 2)} MB/s`],
                  ["Disk write", `${formatNumber(sample.disk_write_mb_s, 2)} MB/s`],
                  ["Uptime", formatUptime(sample.uptime_seconds)],
                  ["Status", sample.collection_status],
                ].map(([label, value]) => (
                  <div key={label} className="flex justify-between px-4 py-2.5 sm:px-5">
                    <dt className="text-muted">{label}</dt>
                    <dd className="font-mono text-fg">{value}</dd>
                  </div>
                ))}
              </dl>
            </Card>

            <Card>
              <PanelHeader title="Sampling" icon={Activity} subtitle="Collection behaviour" />
              <div className="space-y-3 p-4 text-xs leading-relaxed text-muted sm:p-5">
                <div className="flex justify-between">
                  <span>History samples</span>
                  <span className="font-mono text-fg">{history.data?.total ?? 0}</span>
                </div>
                <div className="flex justify-between">
                  <span>Resolution</span>
                  <span className="font-mono text-fg">
                    {history.data?.resolution_seconds
                      ? `${history.data.resolution_seconds}s`
                      : "—"}
                  </span>
                </div>
                <p>
                  The monitor runs in a separate daemon thread. Opening this page does not
                  start or speed up collection; polling only reads what already exists.
                </p>
                <p>
                  Rate metrics are derived from counter deltas over the elapsed monotonic
                  time. A counter reset or the first sample is reported as missing, never
                  guessed.
                </p>
              </div>
            </Card>
          </div>
        </>
      )}

      {history.loading && !history.data ? (
        <Card>
          <Skeleton className="m-4 h-24" />
        </Card>
      ) : null}
    </div>
  );
}
