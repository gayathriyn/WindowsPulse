"use client";

import { useMemo, useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  Info,
  Play,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";

import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  InfoBanner,
  LoadingPanel,
  PageIntro,
  PanelHeader,
} from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import { formatDateTime, formatNumber, humanizeKey } from "@/lib/format";
import { api } from "@/services/api";
import type { Anomaly, AnomalyList } from "@/types";

const TYPES = [
  { value: "", label: "All rules" },
  { value: "sustained_high_cpu", label: "Sustained high CPU" },
  { value: "unusual_memory_consumption", label: "Unusual memory" },
  { value: "cpu_spike", label: "Sudden CPU spike" },
  { value: "low_available_memory", label: "Low available memory" },
  { value: "low_disk_space", label: "Low disk space" },
  { value: "network_activity_change", label: "Network change" },
  { value: "disk_activity_spike", label: "Disk activity spike" },
];

function toneFor(severity: Anomaly["severity"]) {
  if (severity === "critical") return "danger" as const;
  if (severity === "warning") return "warning" as const;
  return "info" as const;
}

export default function AnomaliesPage() {
  const [severity, setSeverity] = useState("");
  const [anomalyType, setAnomalyType] = useState("");
  const [hours, setHours] = useState(24);
  const [running, setRunning] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [runError, setRunError] = useState<string | null>(null);

  const path = useMemo(() => {
    const query = new URLSearchParams({ hours: String(hours) });
    if (severity) query.set("severity", severity);
    if (anomalyType) query.set("anomaly_type", anomalyType);
    return `/api/anomalies?${query.toString()}`;
  }, [hours, severity, anomalyType]);

  const { data, error, loading, refresh, refreshing } = useApi<AnomalyList>(path, {
    intervalMs: 15000,
  });

  const evaluate = async () => {
    setRunning(true);
    setRunError(null);
    setMessage(null);
    try {
      const result = await api.evaluateAnomalies(false);
      setMessage(result.message);
      refresh();
    } catch (err) {
      setRunError(err instanceof Error ? err.message : "Evaluation failed.");
    } finally {
      setRunning(false);
    }
  };

  const counts = useMemo(() => {
    const items = data?.items ?? [];
    return {
      critical: items.filter((item) => item.severity === "critical").length,
      warning: items.filter((item) => item.severity === "warning").length,
      info: items.filter((item) => item.severity === "info").length,
    };
  }, [data]);

  return (
    <div className="space-y-5">
      <PageIntro
        title="Anomaly detection"
        description="Explainable, rule-based findings built from stored telemetry. Every finding names the metric, the observed value, the threshold and a diagnostic next step."
        action={
          <div className="flex items-center gap-2">
            <Button size="sm" onClick={refresh} disabled={refreshing}>
              <RefreshCw size={13} className={refreshing ? "animate-spin" : ""} /> Refresh
            </Button>
            <Button size="sm" variant="primary" onClick={evaluate} disabled={running}>
              <Play size={13} /> {running ? "Evaluating…" : "Run detection now"}
            </Button>
          </div>
        }
      />

      <InfoBanner tone="info">
        <strong className="font-medium text-fg">No AI or machine learning is used.</strong>{" "}
        Each rule needs a minimum number of samples before it fires, so one busy moment is not
        reported as a system failure. Detection runs after every stored sample and can also be
        started manually.
      </InfoBanner>

      {message ? (
        <InfoBanner tone="success">{message}</InfoBanner>
      ) : null}
      {runError ? <InfoBanner tone="danger">{runError}</InfoBanner> : null}

      <div className="grid gap-4 sm:grid-cols-3">
        <Card className="flex items-center justify-between p-4">
          <div>
            <p className="text-[11px] uppercase tracking-wider text-muted">Critical</p>
            <p className="mt-1 font-mono text-xl font-semibold text-red-500">{counts.critical}</p>
          </div>
          <ShieldAlert className="text-red-500" size={20} />
        </Card>
        <Card className="flex items-center justify-between p-4">
          <div>
            <p className="text-[11px] uppercase tracking-wider text-muted">Warnings</p>
            <p className="mt-1 font-mono text-xl font-semibold text-amber-500">{counts.warning}</p>
          </div>
          <AlertTriangle className="text-amber-500" size={20} />
        </Card>
        <Card className="flex items-center justify-between p-4">
          <div>
            <p className="text-[11px] uppercase tracking-wider text-muted">Informational</p>
            <p className="mt-1 font-mono text-xl font-semibold text-sky-500">{counts.info}</p>
          </div>
          <Info className="text-sky-500" size={20} />
        </Card>
      </div>

      <div className="grid gap-4 xl:grid-cols-[1fr_320px]">
        <Card>
          <div className="flex flex-wrap items-center gap-2 border-b border-border px-4 py-3">
            <select
              value={severity}
              onChange={(event) => setSeverity(event.target.value)}
              className="rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-fg"
              aria-label="Filter by severity"
            >
              <option value="">All severities</option>
              <option value="critical">Critical</option>
              <option value="warning">Warning</option>
              <option value="info">Information</option>
            </select>
            <select
              value={anomalyType}
              onChange={(event) => setAnomalyType(event.target.value)}
              className="rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-fg"
              aria-label="Filter by rule"
            >
              {TYPES.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
            <select
              value={hours}
              onChange={(event) => setHours(Number(event.target.value))}
              className="rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-fg"
              aria-label="Time window"
            >
              <option value={1}>Last hour</option>
              <option value={6}>Last 6 hours</option>
              <option value={24}>Last 24 hours</option>
              <option value={168}>Last 7 days</option>
            </select>
            <span className="ml-auto text-[11px] text-muted">
              {data?.total ?? 0} findings
            </span>
          </div>

          {loading && !data ? (
            <LoadingPanel rows={6} />
          ) : error && !data ? (
            <ErrorState message={error} retry={refresh} />
          ) : !data?.items.length ? (
            <EmptyState
              icon={ShieldCheck}
              title="No anomalies for this filter"
              description="Nothing crossed a threshold in this window. Run detection or pick a longer window. On Windows, check that the monitor has been running."
            />
          ) : (
            <ul className="divide-y divide-border">
              {data.items.map((item) => (
                <li key={item.id} className="px-4 py-3 sm:px-5">
                  <details className="group">
                    <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2">
                      <Badge tone={toneFor(item.severity)}>{item.severity}</Badge>
                      <span className="text-[13px] font-medium text-fg">
                        {humanizeKey(item.anomaly_type)}
                      </span>
                      <span className="font-mono text-[11px] text-muted">
                        {item.metric}: {formatNumber(item.observed_value, 2)} (limit{" "}
                        {formatNumber(item.threshold_value, 2)})
                      </span>
                      <span className="ml-auto flex items-center gap-1 text-[10px] text-muted">
                        {formatDateTime(item.detected_at)}
                        <ChevronDown
                          size={13}
                          className="transition-transform group-open:rotate-180"
                        />
                      </span>
                    </summary>
                    <div className="mt-2.5 space-y-2.5 border-l-2 border-border pl-3">
                      <p className="text-xs leading-relaxed text-muted">
                        {item.explanation}
                      </p>
                      <div className="rounded-md border border-border bg-raised px-3 py-2">
                        <p className="text-[10px] font-medium uppercase tracking-wider text-muted">
                          Recommended diagnostic action
                        </p>
                        <p className="mt-1 text-xs leading-relaxed text-fg">
                          {item.recommendation}
                        </p>
                      </div>
                      <p className="font-mono text-[10px] text-muted">
                        Finding #{item.id} · samples considered: {item.sample_count}
                      </p>
                    </div>
                  </details>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card className="h-fit">
          <PanelHeader
            title="Active thresholds"
            subtitle="Stored in SQLite and editable in Settings"
            icon={ShieldAlert}
          />
          <dl className="divide-y divide-border text-[11px]">
            {Object.entries(data?.active_thresholds ?? {}).map(([key, value]) => (
              <div key={key} className="flex items-center justify-between gap-3 px-4 py-2">
                <dt className="text-muted">{humanizeKey(key)}</dt>
                <dd className="font-mono text-fg">{value}</dd>
              </div>
            ))}
            {!data ? (
              <div className="px-4 py-6 text-center text-muted">Loading thresholds…</div>
            ) : null}
          </dl>
          <div className="border-t border-border px-4 py-3 text-[10px] leading-relaxed text-muted">
            Sustained rules average the last N samples. Spike rules compare the newest sample
            with the recent baseline. A per-rule cooldown stops duplicate findings.
          </div>
        </Card>
      </div>
    </div>
  );
}
