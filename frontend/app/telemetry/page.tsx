"use client";

import { useMemo, useState } from "react";
import { Activity, Database, HardDrive, Network, RefreshCw, Timer } from "lucide-react";

import { SERIES_COLORS, TrendChart, type ChartPoint } from "@/components/charts";
import {
  Badge,
  Button,
  Card,
  ErrorState,
  InfoBanner,
  LoadingPanel,
  PageIntro,
  PanelHeader,
  Skeleton,
  StatCard,
} from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import { formatDateTime, formatKbps, formatNumber, formatPercent, formatTime } from "@/lib/format";
import type { TelemetryHistory, TelemetryStats } from "@/types";

const RANGES = [
  { label: "Last hour", hours: 1 },
  { label: "Last 6 hours", hours: 6 },
  { label: "Last 24 hours", hours: 24 },
  { label: "Last 7 days", hours: 168 },
];

export default function TelemetryPage() {
  const [hours, setHours] = useState(6);
  const history = useApi<TelemetryHistory>(
    `/api/telemetry/history?hours=${hours}&limit=400`,
    { intervalMs: 15000 }
  );
  const stats = useApi<TelemetryStats>(`/api/telemetry/stats?hours=${hours}`, {
    intervalMs: 15000,
  });

  const chart = useMemo<ChartPoint[]>(
    () =>
      (history.data?.items ?? []).map((item) => ({
        time: formatTime(item.timestamp),
        cpu: item.cpu_percent,
        memory: item.memory_percent,
        disk: item.disk_percent,
        net: item.net_total_kb_s,
      })),
    [history.data]
  );

  const recent = [...(history.data?.items ?? [])].slice(-15).reverse();

  return (
    <div className="space-y-5">
      <PageIntro
        title="Telemetry history"
        description="Historical samples persisted in SQLite. Long ranges are downsampled evenly so charts stay responsive and payloads stay small."
        action={
          <div className="flex flex-wrap items-center gap-1.5">
            {RANGES.map((range) => (
              <Button
                key={range.hours}
                size="sm"
                variant={hours === range.hours ? "primary" : "secondary"}
                onClick={() => setHours(range.hours)}
              >
                {range.label}
              </Button>
            ))}
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                history.refresh();
                stats.refresh();
              }}
              aria-label="Refresh telemetry"
            >
              <RefreshCw
                size={13}
                className={history.refreshing ? "animate-spin" : ""}
              />
            </Button>
          </div>
        }
      />

      {history.error && !history.data ? (
        <Card>
          <ErrorState message={history.error} retry={history.refresh} />
        </Card>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              label="Samples in window"
              value={formatNumber(stats.data?.sample_count ?? 0, 0)}
              hint={
                stats.data?.start
                  ? `${formatDateTime(stats.data.start)} → ${stats.data.end ? formatTime(stats.data.end) : "now"}`
                  : "Waiting for collection"
              }
              icon={Database}
            />
            <StatCard
              label="Average CPU"
              value={formatNumber(stats.data?.cpu_avg)}
              unit="%"
              hint={`Peak ${formatPercent(stats.data?.cpu_max)}`}
              icon={Activity}
            />
            <StatCard
              label="Average memory"
              value={formatNumber(stats.data?.memory_avg)}
              unit="%"
              hint={`Peak ${formatPercent(stats.data?.memory_max)}`}
              icon={HardDrive}
            />
            <StatCard
              label="Sampling interval"
              value={formatNumber(stats.data?.sample_interval_seconds, 1)}
              unit="s"
              hint="Measured between stored timestamps"
              icon={Timer}
            />
          </div>

          {history.loading && !history.data ? (
            <Card>
              <LoadingPanel rows={6} />
            </Card>
          ) : (
            <>
              <Card>
                <PanelHeader
                  title="CPU and memory"
                  subtitle={`${history.data?.items.length ?? 0} points shown of ${history.data?.total ?? 0} stored`}
                  icon={Activity}
                  action={
                    <Badge tone="info">{hours === 168 ? "7 days" : `${hours}h`}</Badge>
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
                    emptyMessage="No telemetry in this window yet. Keep the monitor running."
                  />
                </div>
              </Card>

              <div className="grid gap-4 lg:grid-cols-2">
                <Card>
                  <PanelHeader title="Disk utilization" icon={HardDrive} />
                  <div className="p-4 sm:p-5">
                    <TrendChart
                      data={chart}
                      series={[
                        { key: "disk", label: "Disk used %", color: SERIES_COLORS.disk },
                      ]}
                      height={210}
                      domain={[0, 100]}
                    />
                  </div>
                </Card>
                <Card>
                  <PanelHeader title="Network throughput" icon={Network} />
                  <div className="p-4 sm:p-5">
                    <TrendChart
                      data={chart}
                      series={[
                        { key: "net", label: "Total KB/s", color: SERIES_COLORS.net },
                      ]}
                      height={210}
                      unit=" KB/s"
                    />
                  </div>
                </Card>
              </div>

              <Card>
                <PanelHeader
                  title="Recent stored samples"
                  subtitle="Newest first, limited to 15 rows"
                  icon={Database}
                />
                {recent.length ? (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-border bg-raised/60 text-[10px] uppercase tracking-wider text-muted">
                        <tr>
                          <th className="px-4 py-2.5 font-medium">Time</th>
                          <th className="px-4 py-2.5 font-medium">CPU</th>
                          <th className="px-4 py-2.5 font-medium">Memory</th>
                          <th className="px-4 py-2.5 font-medium">Disk</th>
                          <th className="px-4 py-2.5 font-medium">Network</th>
                          <th className="px-4 py-2.5 font-medium">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {recent.map((row) => (
                          <tr key={row.timestamp} className="hover:bg-raised/40">
                            <td className="px-4 py-2.5 font-mono text-[11px] text-fg">
                              {formatDateTime(row.timestamp)}
                            </td>
                            <td className="tabular px-4 py-2.5 font-mono text-[11px] text-fg">
                              {formatPercent(row.cpu_percent)}
                            </td>
                            <td className="tabular px-4 py-2.5 font-mono text-[11px] text-fg">
                              {formatPercent(row.memory_percent)}
                            </td>
                            <td className="tabular px-4 py-2.5 font-mono text-[11px] text-fg">
                              {formatPercent(row.disk_percent)}
                            </td>
                            <td className="tabular px-4 py-2.5 font-mono text-[11px] text-fg">
                              {formatKbps(row.net_total_kb_s)}
                            </td>
                            <td className="px-4 py-2.5">
                              <Badge tone={row.collection_status === "ok" ? "success" : "warning"}>
                                {row.collection_status ?? "unknown"}
                              </Badge>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <div className="px-4 py-8 text-center text-xs text-muted">
                    No samples stored yet.
                  </div>
                )}
              </Card>

              <InfoBanner tone="neutral">
                Retention is configured in Settings. Expired rows are removed by the monitor
                at the configured interval. Each sample is validated before storage, and
                duplicate timestamps are rejected.
              </InfoBanner>
            </>
          )}
        </>
      )}

      {history.refreshing && history.data ? (
        <p className="flex items-center gap-1.5 text-[10px] text-muted">
          <Skeleton className="h-2 w-2 rounded-full" /> Refreshing telemetry…
        </p>
      ) : null}
    </div>
  );
}
