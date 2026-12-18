"use client";

import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  Cpu,
  HardDrive,
  ListTree,
  MemoryStick,
  Network,
  RefreshCw,
  ShieldCheck,
  Timer,
} from "lucide-react";

import { SERIES_COLORS, Sparkline, TrendChart, type ChartPoint } from "@/components/charts";
import {
  Badge,
  Button,
  Card,
  EmptyState,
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
  formatDateTime,
  formatKbps,
  formatMBtoGB,
  formatNumber,
  formatPercent,
  formatTime,
  formatUptime,
  humanizeKey,
  relativeTime,
  toneForPercent,
} from "@/lib/format";
import type { Anomaly, OverviewData, ProcessInfo, ReliabilityEvent } from "@/types";

function chartData(data: OverviewData): ChartPoint[] {
  const points = data.history.length
    ? data.history
    : [data.sample];
  return points.map((item) => ({
    time: formatTime(item.timestamp),
    cpu: item.cpu_percent,
    memory: item.memory_percent,
    disk: item.disk_percent,
    net:
      item.net_sent_kb_s === null && item.net_recv_kb_s === null
        ? null
        : (item.net_sent_kb_s ?? 0) + (item.net_recv_kb_s ?? 0),
  }));
}

function severityTone(severity: Anomaly["severity"]) {
  if (severity === "critical") return "danger" as const;
  if (severity === "warning") return "warning" as const;
  return "info" as const;
}

function ProcessRows({ items, metric }: { items: ProcessInfo[]; metric: "cpu" | "memory" }) {
  if (!items.length) {
    return (
      <div className="px-4 py-8 text-center text-xs text-muted">
        No process data is available yet.
      </div>
    );
  }
  const top = Math.max(
    1,
    ...items.map((item) => (metric === "cpu" ? item.cpu_percent ?? 0 : item.memory_mb ?? 0))
  );
  return (
    <ul className="divide-y divide-border">
      {items.map((item) => {
        const value = metric === "cpu" ? item.cpu_percent : item.memory_mb;
        return (
          <li key={`${item.pid}-${item.name}`} className="px-4 py-2.5 sm:px-5">
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <p className="truncate text-[13px] font-medium text-fg">{item.name}</p>
                <p className="font-mono text-[10px] text-muted">PID {item.pid}</p>
              </div>
              <span className="tabular shrink-0 font-mono text-xs text-fg">
                {metric === "cpu" ? formatPercent(value) : formatMBtoGB(value)}
              </span>
            </div>
            <Meter
              className="mt-2"
              value={((value ?? 0) / top) * 100}
              tone={metric === "cpu" ? "info" : "warning"}
            />
          </li>
        );
      })}
    </ul>
  );
}

function AnomalyRows({ items }: { items: Anomaly[] }) {
  if (!items.length) {
    return (
      <EmptyState
        icon={ShieldCheck}
        title="No anomalies detected"
        description="Rules need several samples before they fire. Keep the monitor running; findings appear here."
      />
    );
  }
  return (
    <ul className="divide-y divide-border">
      {items.map((item) => (
        <li key={item.id} className="px-4 py-3 sm:px-5">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={severityTone(item.severity)}>{item.severity}</Badge>
            <span className="text-[13px] font-medium text-fg">
              {humanizeKey(item.anomaly_type)}
            </span>
            <span className="ml-auto text-[10px] text-muted">
              {relativeTime(item.detected_at)}
            </span>
          </div>
          <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-muted">
            {item.explanation}
          </p>
        </li>
      ))}
    </ul>
  );
}

function EventRows({ items, windows }: { items: ReliabilityEvent[]; windows: boolean }) {
  if (!items.length) {
    return (
      <EmptyState
        icon={AlertTriangle}
        title="No reliability events stored"
        description={
          windows
            ? "Open Reliability Events and use Refresh to import the newest System and Application events."
            : "The Windows Event Log is not available on this host. No events are generated."
        }
      />
    );
  }
  return (
    <ul className="divide-y divide-border">
      {items.map((item) => (
        <li key={item.id} className="px-4 py-3 sm:px-5">
          <div className="flex flex-wrap items-center gap-2">
            <Badge
              tone={
                item.severity === "critical" || item.severity === "error"
                  ? "danger"
                  : item.severity === "warning"
                    ? "warning"
                    : "info"
              }
            >
              {item.severity}
            </Badge>
            <span className="text-[13px] font-medium text-fg">
              Event {item.event_id}
            </span>
            <span className="truncate text-[11px] text-muted">{item.source}</span>
            <span className="ml-auto text-[10px] text-muted">
              {relativeTime(item.timestamp)}
            </span>
          </div>
          <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-muted">
            {item.description}
          </p>
        </li>
      ))}
    </ul>
  );
}

function OverviewSkeleton() {
  return (
    <div className="space-y-5">
      <div className="space-y-2">
        <Skeleton className="h-7 w-52" />
        <Skeleton className="h-4 w-96 max-w-full" />
      </div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, index) => (
          <Card key={index} className="space-y-3 p-4">
            <Skeleton className="h-3 w-24" />
            <Skeleton className="h-7 w-28" />
            <Skeleton className="h-10" />
          </Card>
        ))}
      </div>
      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <LoadingPanel rows={5} />
        </Card>
        <Card>
          <LoadingPanel rows={5} />
        </Card>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <LoadingPanel rows={4} />
        </Card>
        <Card>
          <LoadingPanel rows={4} />
        </Card>
      </div>
    </div>
  );
}

export default function OverviewPage() {
  const { data, error, loading, refresh, refreshing, lastUpdated } =
    useApi<OverviewData>("/api/system/overview", { intervalMs: 4000 });

  if (loading && !data) return <OverviewSkeleton />;

  if (error && !data) {
    return (
      <div className="space-y-5">
        <PageIntro
          title="Overview"
          description="Live system health from the local WindowsPulse engine."
        />
        <Card>
          <ErrorState
            title="The dashboard cannot reach the monitoring API"
            message={`${error} Make sure the backend is running on port 8000 and the monitor is enabled.`}
            retry={refresh}
          />
        </Card>
      </div>
    );
  }

  if (!data) return null;

  const sample = data.sample;
  const chart = chartData(data);
  const netTotal =
    sample.net_sent_kb_s === null && sample.net_recv_kb_s === null
      ? null
      : (sample.net_sent_kb_s ?? 0) + (sample.net_recv_kb_s ?? 0);
  const monitoring = data.monitor;

  return (
    <div className="space-y-5">
      <PageIntro
        title="System overview"
        description="Live measurements from this host. Every value comes from the monitoring engine and stored telemetry, not from sample data."
        action={
          <div className="flex items-center gap-2">
            <span className="text-[11px] text-muted">
              {lastUpdated ? `Updated ${formatTime(lastUpdated.toISOString())}` : "Waiting for data"}
            </span>
            <Button size="sm" onClick={refresh} disabled={refreshing}>
              <RefreshCw size={13} className={refreshing ? "animate-spin" : ""} /> Refresh
            </Button>
          </div>
        }
      />

      {sample.missing_metrics.length ? (
        <InfoBanner tone="warning">
          <strong className="font-medium text-fg">Partial sample.</strong>{" "}
          Some metrics could not be read: {sample.missing_metrics.slice(0, 4).join("; ")}
          {sample.missing_metrics.length > 4 ? "…" : ""}. Missing values show as “—”.
        </InfoBanner>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="CPU utilization"
          value={formatNumber(sample.cpu_percent)}
          unit="%"
          hint={`${formatNumber(sample.cpu_percent, 0)} of 100 percent`}
          icon={Cpu}
          tone={toneForPercent(sample.cpu_percent)}
        >
          <Sparkline data={chart} dataKey="cpu" color={SERIES_COLORS.cpu} />
        </StatCard>
        <StatCard
          label="Memory utilization"
          value={formatNumber(sample.memory_percent)}
          unit="%"
          hint={`${formatMBtoGB(sample.memory_available_mb)} available`}
          icon={MemoryStick}
          tone={toneForPercent(sample.memory_percent)}
        >
          <Sparkline data={chart} dataKey="memory" color={SERIES_COLORS.memory} />
        </StatCard>
        <StatCard
          label="System disk"
          value={formatNumber(sample.disk_percent)}
          unit="%"
          hint={`${formatNumber(sample.disk_free_gb)} GB free of ${formatNumber(sample.disk_total_gb)} GB`}
          icon={HardDrive}
          tone={toneForPercent(sample.disk_percent)}
        >
          <div className="mt-3">
            <Meter value={sample.disk_percent} tone={toneForPercent(sample.disk_percent)} />
          </div>
        </StatCard>
        <StatCard
          label="Network throughput"
          value={netTotal === null ? "—" : formatKbps(netTotal)}
          hint={`↑ ${formatKbps(sample.net_sent_kb_s)} · ↓ ${formatKbps(sample.net_recv_kb_s)}`}
          icon={Network}
          tone="info"
        >
          <Sparkline data={chart} dataKey="net" color={SERIES_COLORS.net} />
        </StatCard>
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <PanelHeader
            title="CPU and memory, last 15 minutes"
            subtitle={`${data.history.length} stored samples · source: live collection + SQLite`}
            icon={Activity}
            action={
              <Link
                href="/performance"
                className="inline-flex items-center gap-1 text-[11px] text-accent hover:underline"
              >
                Live monitor <ArrowUpRight size={12} />
              </Link>
            }
          />
          <div className="p-4 sm:p-5">
            <TrendChart
              data={chart}
              series={[
                { key: "cpu", label: "CPU %", color: SERIES_COLORS.cpu },
                { key: "memory", label: "Memory %", color: SERIES_COLORS.memory },
              ]}
              height={260}
              domain={[0, 100]}
              emptyMessage="History is empty. The chart fills as the background monitor stores samples."
            />
          </div>
        </Card>

        <div className="space-y-4">
          <Card>
            <PanelHeader title="Host state" icon={Timer} subtitle="Current session" />
            <dl className="divide-y divide-border">
              <div className="flex items-center justify-between px-4 py-2.5 text-xs sm:px-5">
                <dt className="text-muted">Uptime</dt>
                <dd className="font-mono text-fg">{formatUptime(sample.uptime_seconds)}</dd>
              </div>
              <div className="flex items-center justify-between px-4 py-2.5 text-xs sm:px-5">
                <dt className="text-muted">Processes read</dt>
                <dd className="font-mono text-fg">{data.process_count}</dd>
              </div>
              <div className="flex items-center justify-between px-4 py-2.5 text-xs sm:px-5">
                <dt className="text-muted">Access denied</dt>
                <dd className="font-mono text-fg">{data.access_denied_count}</dd>
              </div>
              <div className="flex items-center justify-between px-4 py-2.5 text-xs sm:px-5">
                <dt className="text-muted">Boot time</dt>
                <dd className="font-mono text-[11px] text-fg">
                  {formatDateTime(data.boot_time)}
                </dd>
              </div>
              <div className="flex items-center justify-between px-4 py-2.5 text-xs sm:px-5">
                <dt className="text-muted">Collection status</dt>
                <dd>
                  <Badge tone={sample.collection_status === "ok" ? "success" : "warning"}>
                    {sample.collection_status}
                  </Badge>
                </dd>
              </div>
            </dl>
          </Card>

          <Card>
            <PanelHeader
              title="Monitoring service"
              subtitle={`Sampling every ${monitoring.sampling_interval_seconds}s`}
              icon={Activity}
              action={
                <Badge tone={monitoring.running ? "success" : "warning"}>
                  {monitoring.running ? "Running" : "Stopped"}
                </Badge>
              }
            />
            <div className="space-y-2 p-4 text-xs sm:p-5">
              <div className="flex justify-between">
                <span className="text-muted">Samples collected</span>
                <span className="font-mono text-fg">{monitoring.samples_collected}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted">Last sample</span>
                <span className="font-mono text-fg">
                  {monitoring.last_sample_at ? formatTime(monitoring.last_sample_at) : "—"}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted">Consecutive errors</span>
                <span className="font-mono text-fg">{monitoring.consecutive_errors}</span>
              </div>
              {monitoring.last_error ? (
                <p className="rounded-md border border-red-500/25 bg-red-500/5 px-2 py-1.5 text-[11px] text-red-500">
                  {monitoring.last_error}
                </p>
              ) : null}
              {!monitoring.enabled ? (
                <p className="text-[11px] text-muted">
                  The monitor is disabled by configuration. Enable it on the backend to
                  collect telemetry.
                </p>
              ) : null}
            </div>
          </Card>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <PanelHeader
            title="Top CPU consumers"
            subtitle="Live process snapshot"
            icon={Cpu}
            action={
              <Link href="/processes" className="text-[11px] text-accent hover:underline">
                Process Analyzer
              </Link>
            }
          />
          <ProcessRows items={data.top_cpu} metric="cpu" />
        </Card>
        <Card>
          <PanelHeader
            title="Top memory consumers"
            subtitle="Working set, live snapshot"
            icon={MemoryStick}
            action={
              <Link href="/processes?sort=memory" className="text-[11px] text-accent hover:underline">
                Process Analyzer
              </Link>
            }
          />
          <ProcessRows items={data.top_memory} metric="memory" />
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <PanelHeader
            title="Recent anomalies"
            subtitle="Rule-based findings, newest first"
            icon={AlertTriangle}
            action={
              <Link href="/anomalies" className="text-[11px] text-accent hover:underline">
                All findings
              </Link>
            }
          />
          <AnomalyRows items={data.anomalies} />
        </Card>
        <Card>
          <PanelHeader
            title="Recent reliability events"
            subtitle="Windows System and Application logs"
            icon={ListTree}
            action={
              <Link href="/reliability" className="text-[11px] text-accent hover:underline">
                Event details
              </Link>
            }
          />
          <EventRows
            items={data.reliability_events}
            windows={data.platform.windows_features}
          />
        </Card>
      </div>
    </div>
  );
}
