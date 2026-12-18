"use client";

import { useState } from "react";
import {
  Cpu,
  HardDrive,
  Info,
  MemoryStick,
  Monitor,
  Network,
  RefreshCw,
  ShieldCheck,
  Timer,
} from "lucide-react";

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
  formatDateTime,
  formatNumber,
  formatPercent,
  formatUptime,
  toneForPercent,
} from "@/lib/format";
import type { SystemInfo } from "@/types";

function InfoSkeleton() {
  return (
    <div className="space-y-5">
      <Skeleton className="h-8 w-64" />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, index) => (
          <Card key={index}>
            <LoadingPanel rows={4} />
          </Card>
        ))}
      </div>
      <Card>
        <LoadingPanel rows={6} />
      </Card>
    </div>
  );
}

export default function SystemInfoPage() {
  const [refreshKey, setRefreshKey] = useState(0);
  const { data, error, loading, refresh, refreshing } = useApi<SystemInfo>(
    `/api/system/info?key=${refreshKey}`,
    { intervalMs: 30000 }
  );

  if (loading && !data) return <InfoSkeleton />;

  if (error && !data) {
    return (
      <div className="space-y-5">
        <PageIntro
          title="System information"
          description="Operating system, processor, memory, disks and network interfaces."
        />
        <Card>
          <ErrorState message={error} retry={refresh} />
        </Card>
      </div>
    );
  }
  if (!data) return null;

  const { os, cpu, memory, disks, network, warnings } = data;

  return (
    <div className="space-y-5">
      <PageIntro
        title="System information"
        description="Static configuration read from the host. Sensitive identifiers such as MAC addresses, product keys and serial numbers are not collected."
        action={
          <Button
            size="sm"
            onClick={() => {
              setRefreshKey((value) => value + 1);
              refresh();
            }}
            disabled={refreshing}
          >
            <RefreshCw size={13} className={refreshing ? "animate-spin" : ""} /> Re-read
          </Button>
        }
      />

      {!os.is_windows ? (
        <InfoBanner tone="warning">
          <strong className="font-medium text-fg">This host is {os.name}.</strong>{" "}
          Windows registry details, Windows build numbers and the Event Log need Windows 10
          or 11. Other values are real readings from this machine.
        </InfoBanner>
      ) : null}

      {warnings.length ? (
        <InfoBanner tone="warning">
          <strong className="font-medium text-fg">Collection notes:</strong>{" "}
          {warnings.join(" · ")}
        </InfoBanner>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Operating system"
          value={os.name}
          hint={`${os.version} · ${os.architecture}`}
          icon={Monitor}
          tone="info"
        >
          <p className="mt-3 font-mono text-[11px] text-muted">
            Build {os.build ?? "unavailable"} · release {os.release}
          </p>
        </StatCard>
        <StatCard
          label="Hostname"
          value={os.hostname}
          hint={os.display_version ? `Display version ${os.display_version}` : "Local machine"}
          icon={Info}
        >
          <p className="mt-3 text-[11px] text-muted">
            Platform: {data.platform.platform} · collected {formatDateTime(data.collected_at)}
          </p>
        </StatCard>
        <StatCard
          label="Processor"
          value={cpu.logical_count !== null ? String(cpu.logical_count) : "—"}
          unit="logical CPUs"
          hint={cpu.model}
          icon={Cpu}
        >
          <p className="mt-3 font-mono text-[11px] text-muted">
            {cpu.physical_count ?? "—"} physical · {formatNumber(cpu.current_frequency_mhz, 0)} MHz
          </p>
        </StatCard>
        <StatCard
          label="Memory"
          value={formatNumber(memory.total_gb, 2)}
          unit="GB"
          hint={`${formatPercent(memory.percent)} in use · ${formatNumber(memory.available_gb, 2)} GB free`}
          icon={MemoryStick}
          tone={toneForPercent(memory.percent)}
        >
          <div className="mt-3">
            <Meter value={memory.percent} tone={toneForPercent(memory.percent)} />
          </div>
        </StatCard>
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <Card>
          <PanelHeader title="Operating system" icon={Monitor} subtitle="Identity and version" />
          <dl className="divide-y divide-border text-xs">
            {[
              ["Name", os.name],
              ["Version", os.version],
              ["Release", os.release],
              ["Build", os.build ?? "Not reported"],
              ["Architecture", os.architecture],
              ["Hostname", os.hostname],
              ["Windows detected", os.is_windows ? "Yes" : "No"],
              ["Boot time", formatDateTime(data.boot_time)],
              ["Uptime", formatUptime(data.uptime_seconds)],
            ].map(([label, value]) => (
              <div key={label} className="flex items-start justify-between gap-4 px-4 py-2.5">
                <dt className="shrink-0 text-muted">{label}</dt>
                <dd className="text-right font-medium text-fg">{value}</dd>
              </div>
            ))}
          </dl>
        </Card>

        <Card>
          <PanelHeader title="Processor and memory" icon={Cpu} subtitle="Hardware capacity" />
          <dl className="divide-y divide-border text-xs">
            {[
              ["CPU model", cpu.model],
              ["Architecture", cpu.architecture],
              ["Logical CPUs", cpu.logical_count ?? "—"],
              ["Physical CPUs", cpu.physical_count ?? "Not reported"],
              ["Max frequency", cpu.max_frequency_mhz ? `${cpu.max_frequency_mhz} MHz` : "—"],
              ["Memory total", `${formatNumber(memory.total_gb, 2)} GB`],
              ["Memory used", `${formatNumber(memory.used_gb, 2)} GB`],
              ["Memory available", `${formatNumber(memory.available_gb, 2)} GB`],
              ["Swap used", `${formatNumber(memory.swap_used_gb, 2)} GB`],
            ].map(([label, value]) => (
              <div key={label} className="flex items-start justify-between gap-4 px-4 py-2.5">
                <dt className="shrink-0 text-muted">{label}</dt>
                <dd className="break-all text-right font-medium text-fg">{value}</dd>
              </div>
            ))}
          </dl>
        </Card>

        <Card>
          <PanelHeader title="Platform support" icon={ShieldCheck} subtitle="Feature availability" />
          <div className="space-y-3 p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-muted">Windows APIs</span>
              <Badge tone={data.platform.windows_features ? "success" : "warning"}>
                {data.platform.windows_features ? "Available" : "Unavailable"}
              </Badge>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted">Windows Event Log</span>
              <Badge tone={data.platform.event_log ? "success" : "warning"}>
                {data.platform.event_log ? "Available" : "Unavailable"}
              </Badge>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted">Process termination</span>
              <Badge tone="neutral">Not offered</Badge>
            </div>
            <p className="rounded-md border border-border bg-raised p-2.5 text-[11px] leading-relaxed text-muted">
              {data.platform.message}
            </p>
            <p className="text-[11px] leading-relaxed text-muted">
              WindowsPulse does not change system settings and does not end processes.
            </p>
          </div>
        </Card>
      </div>

      <Card>
        <PanelHeader
          title="Disk volumes"
          subtitle="Capacity and free space for mounted volumes"
          icon={HardDrive}
        />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-raised/60 text-[10px] uppercase tracking-wider text-muted">
              <tr>
                <th className="px-4 py-2.5 font-medium">Mount</th>
                <th className="px-4 py-2.5 font-medium">Device</th>
                <th className="px-4 py-2.5 font-medium">Filesystem</th>
                <th className="px-4 py-2.5 font-medium">Total</th>
                <th className="px-4 py-2.5 font-medium">Free</th>
                <th className="px-4 py-2.5 font-medium">Used</th>
                <th className="px-4 py-2.5 font-medium">Utilization</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {disks.map((disk) => (
                <tr key={disk.mountpoint} className="hover:bg-raised/40">
                  <td className="px-4 py-3 font-medium text-fg">{disk.mountpoint}</td>
                  <td className="max-w-[220px] truncate px-4 py-3 font-mono text-[11px] text-muted">
                    {disk.device}
                  </td>
                  <td className="px-4 py-3 text-muted">{disk.filesystem}</td>
                  <td className="tabular px-4 py-3 font-mono text-fg">
                    {formatNumber(disk.total_gb, 1)} GB
                  </td>
                  <td className="tabular px-4 py-3 font-mono text-fg">
                    {formatNumber(disk.free_gb, 1)} GB
                  </td>
                  <td className="tabular px-4 py-3 font-mono text-fg">
                    {formatNumber(disk.used_gb, 1)} GB
                  </td>
                  <td className="px-4 py-3">
                    {disk.accessible ? (
                      <div className="flex items-center gap-2">
                        <Meter
                          className="w-24"
                          value={disk.percent}
                          tone={toneForPercent(disk.percent)}
                        />
                        <span className="tabular font-mono text-[11px] text-fg">
                          {formatPercent(disk.percent)}
                        </span>
                      </div>
                    ) : (
                      <span className="text-[11px] text-red-500">{disk.error}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <PanelHeader
          title="Network interfaces"
          subtitle="Names and IP addresses only; hardware addresses are omitted"
          icon={Network}
        />
        {network.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-raised/60 text-[10px] uppercase tracking-wider text-muted">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Interface</th>
                  <th className="px-4 py-2.5 font-medium">State</th>
                  <th className="px-4 py-2.5 font-medium">Speed</th>
                  <th className="px-4 py-2.5 font-medium">Addresses</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {network.map((item) => (
                  <tr key={item.name} className="hover:bg-raised/40">
                    <td className="px-4 py-3 font-medium text-fg">{item.name}</td>
                    <td className="px-4 py-3">
                      <Badge tone={item.is_up ? "success" : "neutral"}>
                        {item.is_up ? "Up" : "Down"}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-muted">
                      {item.speed_mbps ? `${item.speed_mbps} Mbps` : "—"}
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-muted">
                      {item.addresses.length ? item.addresses.join(", ") : "No IP address"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="px-4 py-8 text-center text-xs text-muted">
            No network interfaces were reported by the platform.
          </div>
        )}
      </Card>

      <p className="flex items-center gap-1.5 text-[10px] text-muted">
        <Timer size={12} /> Values refresh every 30 seconds. Disk and memory readings are
        point-in-time.
      </p>
    </div>
  );
}
