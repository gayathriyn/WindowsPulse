"use client";

import { useMemo, useState } from "react";
import {
  CheckSquare,
  Cpu,
  FileDown,
  FlaskConical,
  HardDrive,
  Info,
  MemoryStick,
  Play,
  Square,
  Timer,
  Zap,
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
  inputClass,
} from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import {
  formatDateTime,
  formatNumber,
  humanizeKey,
} from "@/lib/format";
import { api } from "@/services/api";
import type { BenchmarkList, BenchmarkRun } from "@/types";

const TEST_OPTIONS = [
  {
    key: "cpu",
    label: "CPU workload",
    description: "SHA-256 hash chain, measures operations per second.",
    icon: Cpu,
  },
  {
    key: "memory",
    label: "Memory allocation",
    description: "Allocates 128 MB in 4 MB blocks, measures write and read speed.",
    icon: MemoryStick,
  },
  {
    key: "file_io",
    label: "File I/O",
    description: "Writes and reads a 16 MB temporary file with fsync, then deletes it.",
    icon: HardDrive,
  },
  {
    key: "api_latency",
    label: "API latency",
    description: "20 in-process requests to GET /api/health, reports median and p95.",
    icon: Zap,
  },
];

function metricSummary(run: BenchmarkRun): string {
  const m = run.metrics;
  if (run.test_name === "cpu") return `${formatNumber(Number(m.sha256_chain_ops_per_second), 0)} ops/s`;
  if (run.test_name === "memory") return `${formatNumber(Number(m.write_mb_per_second), 0)} MB/s write`;
  if (run.test_name === "file_io") return `${formatNumber(Number(m.write_mb_per_second), 0)} MB/s write`;
  if (run.test_name === "api_latency") return `${formatNumber(Number(m.median_ms), 2)} ms median`;
  return "—";
}

export default function BenchmarksPage() {
  const [selectedTests, setSelectedTests] = useState<string[]>(["cpu", "memory", "file_io"]);
  const [scale, setScale] = useState(1);
  const [label, setLabel] = useState("");
  const [running, setRunning] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [runError, setRunError] = useState<string | null>(null);
  const [compare, setCompare] = useState<number[]>([]);

  const list = useApi<BenchmarkList>("/api/benchmarks?limit=50", { intervalMs: 0 });

  const toggleTest = (key: string) => {
    setSelectedTests((current) =>
      current.includes(key) ? current.filter((item) => item !== key) : [...current, key]
    );
  };

  const toggleCompare = (id: number) => {
    setCompare((current) => {
      if (current.includes(id)) return current.filter((item) => item !== id);
      if (current.length >= 3) return [...current.slice(1), id];
      return [...current, id];
    });
  };

  const run = async () => {
    if (!selectedTests.length) {
      setRunError("Select at least one benchmark.");
      return;
    }
    setRunning(true);
    setRunError(null);
    setMessage(null);
    try {
      const created = await api.runBenchmarks({
        tests: selectedTests,
        scale,
        label: label.trim(),
      });
      setMessage(
        `${created.length} benchmark run(s) completed. Results are stored in SQLite with the environment snapshot.`
      );
      list.refresh();
    } catch (err) {
      setRunError(err instanceof Error ? err.message : "Benchmark failed.");
    } finally {
      setRunning(false);
    }
  };

  const comparison = useMemo(
    () => (list.data?.items ?? []).filter((item) => compare.includes(item.id)),
    [list.data, compare]
  );

  const metricKeys = useMemo(() => {
    const keys = new Set<string>();
    comparison.forEach((run) => Object.keys(run.metrics).forEach((key) => keys.add(key)));
    return Array.from(keys).slice(0, 8);
  }, [comparison]);

  return (
    <div className="space-y-5">
      <PageIntro
        title="Performance benchmarking"
        description="Small, repeatable, bounded tests. Each run records its configuration, environment, timing and measured throughput. Nothing is scored or estimated."
      />

      <div className="grid gap-4 xl:grid-cols-[1fr_380px]">
        <Card>
          <PanelHeader title="Run benchmarks" icon={FlaskConical} subtitle="Pick tests and a workload scale" />
          <div className="space-y-4 p-4 sm:p-5">
            <div className="grid gap-2 sm:grid-cols-2">
              {TEST_OPTIONS.map((option) => {
                const Icon = option.icon;
                const active = selectedTests.includes(option.key);
                return (
                  <button
                    key={option.key}
                    onClick={() => toggleTest(option.key)}
                    className={`flex items-start gap-2.5 rounded-lg border p-3 text-left transition-colors ${
                      active
                        ? "border-accent/50 bg-accent-soft"
                        : "border-border bg-surface hover:bg-raised"
                    }`}
                    aria-pressed={active}
                  >
                    <span className="mt-0.5 text-accent">
                      {active ? <CheckSquare size={15} /> : <Square size={15} />}
                    </span>
                    <span>
                      <span className="flex items-center gap-1.5 text-xs font-medium text-fg">
                        <Icon size={13} className="text-muted" /> {option.label}
                      </span>
                      <span className="mt-0.5 block text-[11px] leading-relaxed text-muted">
                        {option.description}
                      </span>
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label htmlFor="scale" className="text-xs font-medium text-fg">
                  Workload scale
                </label>
                <select
                  id="scale"
                  value={scale}
                  onChange={(event) => setScale(Number(event.target.value))}
                  className={inputClass}
                >
                  {[1, 2, 3, 4, 5].map((value) => (
                    <option key={value} value={value}>
                      {value}× {value === 1 ? "(default, light load)" : ""}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1.5">
                <label htmlFor="label" className="text-xs font-medium text-fg">
                  Label (optional)
                </label>
                <input
                  id="label"
                  value={label}
                  onChange={(event) => setLabel(event.target.value)}
                  placeholder="e.g. after driver update"
                  maxLength={120}
                  className={inputClass}
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button variant="primary" onClick={run} disabled={running || !selectedTests.length}>
                <Play size={13} /> {running ? "Running…" : "Run selected benchmarks"}
              </Button>
              <span className="text-[11px] text-muted">
                Runs take a few seconds. Higher scale increases load and duration.
              </span>
            </div>

            {message ? <InfoBanner tone="success">{message}</InfoBanner> : null}
            {runError ? <InfoBanner tone="danger">{runError}</InfoBanner> : null}
          </div>
        </Card>

        <Card className="h-fit">
          <PanelHeader title="Methodology" icon={Info} subtitle="What the numbers mean" />
          <div className="space-y-2.5 p-4 text-[11px] leading-relaxed text-muted">
            <p>
              CPU runs a fixed chain of SHA-256 operations. Throughput depends on the current
              CPU frequency, thermal state and background load.
            </p>
            <p>
              Memory allocates and touches 4 MB blocks, then reads them back. It does not
              test swap behaviour.
            </p>
            <p>
              File I/O uses the system temporary directory, calls fsync, and removes the file
              in a finally block. It avoids user documents.
            </p>
            <p>
              API latency uses the in-process FastAPI test client, so it excludes network and
              browser overhead.
            </p>
            <p className="rounded-md border border-border bg-raised p-2 text-muted">
              Compare runs only on the same machine and power plan. A single run is not a
              performance claim.
            </p>
          </div>
        </Card>
      </div>

      <Card>
        <PanelHeader
          title="Benchmark history"
          subtitle="Select up to three runs to compare"
          icon={Timer}
          action={
            compare.length ? (
              <Button size="sm" variant="ghost" onClick={() => setCompare([])}>
                Clear comparison ({compare.length})
              </Button>
            ) : null
          }
        />
        {list.loading && !list.data ? (
          <LoadingPanel rows={6} />
        ) : list.error && !list.data ? (
          <ErrorState message={list.error} retry={list.refresh} />
        ) : !list.data?.items.length ? (
          <EmptyState
            icon={FlaskConical}
            title="No benchmark runs yet"
            description="Run a benchmark above. Results appear here with duration, metrics and the environment they were measured on."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-raised/60 text-[10px] uppercase tracking-wider text-muted">
                <tr>
                  <th className="w-10 px-3 py-2.5 font-medium">Cmp</th>
                  <th className="px-3 py-2.5 font-medium">Test</th>
                  <th className="px-3 py-2.5 font-medium">Started</th>
                  <th className="px-3 py-2.5 font-medium">Label</th>
                  <th className="px-3 py-2.5 font-medium">Duration</th>
                  <th className="px-3 py-2.5 font-medium">Result</th>
                  <th className="px-3 py-2.5 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {list.data.items.map((run) => (
                  <tr key={run.id} className="hover:bg-raised/40">
                    <td className="px-3 py-2.5">
                      <input
                        type="checkbox"
                        checked={compare.includes(run.id)}
                        onChange={() => toggleCompare(run.id)}
                        aria-label={`Compare benchmark ${run.id}`}
                        className="h-3.5 w-3.5 accent-[var(--accent)]"
                      />
                    </td>
                    <td className="px-3 py-2.5">
                      <span className="font-medium text-fg">{humanizeKey(run.test_name)}</span>
                      <span className="ml-1 font-mono text-[10px] text-muted">#{run.id}</span>
                    </td>
                    <td className="px-3 py-2.5 font-mono text-[11px] text-muted">
                      {formatDateTime(run.started_at)}
                    </td>
                    <td className="px-3 py-2.5 text-[11px] text-muted">
                      {String(run.configuration.label ?? "—")}
                    </td>
                    <td className="px-3 py-2.5 font-mono text-[11px] text-fg">
                      {formatNumber(run.duration_seconds, 2)} s
                    </td>
                    <td className="px-3 py-2.5 font-mono text-[11px] text-fg">
                      {metricSummary(run)}
                    </td>
                    <td className="px-3 py-2.5">
                      <Badge tone={run.status === "completed" ? "success" : "danger"}>
                        {run.status}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {comparison.length ? (
        <Card>
          <PanelHeader title="Comparison" subtitle={`${comparison.length} selected run(s)`} icon={FileDown} />
          <div className="overflow-x-auto p-4">
            <div className="mb-3 grid gap-2 sm:grid-cols-3">
              {comparison.map((run) => (
                <div key={run.id} className="rounded-lg border border-border bg-raised p-3 text-xs">
                  <p className="font-medium text-fg">
                    {humanizeKey(run.test_name)} #{run.id}
                  </p>
                  <p className="mt-0.5 text-[10px] text-muted">
                    {formatDateTime(run.started_at)} · scale{" "}
                    {String(run.configuration.scale ?? "—")}
                  </p>
                  <p className="mt-1 font-mono text-[11px] text-fg">
                    {formatNumber(run.duration_seconds, 2)} s total
                  </p>
                </div>
              ))}
            </div>
            <table className="w-full text-left text-[11px]">
              <thead className="border-b border-border text-[10px] uppercase tracking-wider text-muted">
                <tr>
                  <th className="px-3 py-2 font-medium">Metric</th>
                  {comparison.map((run) => (
                    <th key={run.id} className="px-3 py-2 font-medium">
                      {humanizeKey(run.test_name)} #{run.id}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {metricKeys.map((key) => (
                  <tr key={key}>
                    <td className="px-3 py-2 text-muted">{humanizeKey(key)}</td>
                    {comparison.map((run) => (
                      <td key={run.id} className="px-3 py-2 font-mono text-fg">
                        {run.metrics[key] === undefined || run.metrics[key] === null
                          ? "—"
                          : String(run.metrics[key])}
                      </td>
                    ))}
                  </tr>
                ))}
                <tr>
                  <td className="px-3 py-2 text-muted">Environment</td>
                  {comparison.map((run) => (
                    <td key={run.id} className="px-3 py-2 text-[10px] text-muted">
                      {String(run.environment.cpu_model ?? "—")} ·{" "}
                      {String(run.environment.memory_total_gb ?? "—")} GB
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
        </Card>
      ) : null}
    </div>
  );
}
