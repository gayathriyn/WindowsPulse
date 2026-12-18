"use client";

import { useState } from "react";
import {
  Download,
  FileJson,
  FileText,
  Loader2,
  RefreshCw,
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
import { formatBytes, formatDateTime, humanizeKey } from "@/lib/format";
import { api } from "@/services/api";
import type { ReportList } from "@/types";

export default function ReportsPage() {
  const [title, setTitle] = useState("WindowsPulse Diagnostic Report");
  const [hours, setHours] = useState(24);
  const [format, setFormat] = useState<"pdf" | "json">("pdf");
  const [generating, setGenerating] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const list = useApi<ReportList>("/api/reports?limit=50", { intervalMs: 0 });

  const generate = async () => {
    setGenerating(true);
    setMessage(null);
    setError(null);
    try {
      const report = await api.generateReport({ title: title.trim(), hours, format });
      setMessage(
        `Report #${report.id} generated (${formatBytes(report.size_bytes)}). Use Download to open it.`
      );
      list.refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Report generation failed.");
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="space-y-5">
      <PageIntro
        title="Diagnostic reports"
        description="Export the current system configuration, utilization summary, anomalies, reliability events, benchmark results and recommendations as PDF or JSON."
      />

      <div className="grid gap-4 xl:grid-cols-[380px_1fr]">
        <Card className="h-fit">
          <PanelHeader title="Generate report" icon={FileText} subtitle="Data from this host and database" />
          <div className="space-y-4 p-4 sm:p-5">
            <div className="space-y-1.5">
              <label htmlFor="title" className="text-xs font-medium text-fg">
                Title
              </label>
              <input
                id="title"
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                maxLength={200}
                className={inputClass}
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="window" className="text-xs font-medium text-fg">
                Telemetry window
              </label>
              <select
                id="window"
                value={hours}
                onChange={(event) => setHours(Number(event.target.value))}
                className={inputClass}
              >
                <option value={1}>Last hour</option>
                <option value={6}>Last 6 hours</option>
                <option value={24}>Last 24 hours</option>
                <option value={72}>Last 3 days</option>
                <option value={168}>Last 7 days</option>
              </select>
            </div>
            <div className="space-y-1.5">
              <span className="text-xs font-medium text-fg">Format</span>
              <div className="grid grid-cols-2 gap-2">
                {(["pdf", "json"] as const).map((option) => (
                  <button
                    key={option}
                    onClick={() => setFormat(option)}
                    className={`flex items-center justify-center gap-2 rounded-lg border px-3 py-2 text-xs font-medium transition-colors ${
                      format === option
                        ? "border-accent/50 bg-accent-soft text-fg"
                        : "border-border bg-surface text-muted hover:text-fg"
                    }`}
                    aria-pressed={format === option}
                  >
                    {option === "pdf" ? <FileText size={14} /> : <FileJson size={14} />}
                    {option.toUpperCase()}
                  </button>
                ))}
              </div>
            </div>
            <Button variant="primary" className="w-full" onClick={generate} disabled={generating}>
              {generating ? <Loader2 size={14} className="animate-spin" /> : <FileText size={14} />}
              {generating ? "Generating…" : "Generate report"}
            </Button>
            {message ? <InfoBanner tone="success">{message}</InfoBanner> : null}
            {error ? <InfoBanner tone="danger">{error}</InfoBanner> : null}
            <p className="text-[10px] leading-relaxed text-muted">
              Reports contain only collected measurements. No credentials, MAC addresses or
              product keys are included.
            </p>
          </div>
        </Card>

        <Card>
          <PanelHeader
            title="Generated reports"
            subtitle="Stored metadata with a direct download link"
            icon={FileText}
            action={
              <Button size="sm" variant="ghost" onClick={list.refresh} aria-label="Refresh reports">
                <RefreshCw size={13} className={list.refreshing ? "animate-spin" : ""} />
              </Button>
            }
          />
          {list.loading && !list.data ? (
            <LoadingPanel rows={5} />
          ) : list.error && !list.data ? (
            <ErrorState message={list.error} retry={list.refresh} />
          ) : !list.data?.items.length ? (
            <EmptyState
              icon={FileText}
              title="No reports yet"
              description="Generate a PDF or JSON report. It is written to the backend report directory and listed here."
            />
          ) : (
            <ul className="divide-y divide-border">
              {list.data.items.map((report) => (
                <li key={report.id} className="flex flex-wrap items-center gap-3 px-4 py-3 sm:px-5">
                  <span className="rounded-md border border-border bg-raised p-2 text-muted">
                    {report.format === "pdf" ? <FileText size={15} /> : <FileJson size={15} />}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[13px] font-medium text-fg">{report.title}</p>
                    <p className="text-[10px] text-muted">
                      #{report.id} · {formatDateTime(report.created_at)} ·{" "}
                      {formatBytes(report.size_bytes)} · {report.summary.window_hours
                        ? `${report.summary.window_hours}h window`
                        : "—"}
                    </p>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {[
                        ["anomalies", report.summary.anomaly_count],
                        ["events", report.summary.reliability_event_count],
                        ["benchmarks", report.summary.benchmark_count],
                        ["samples", report.summary.telemetry_samples],
                      ].map(([label, value]) => (
                        <span
                          key={String(label)}
                          className="rounded border border-border bg-surface px-1.5 py-0.5 text-[9px] text-muted"
                        >
                          {humanizeKey(String(label))}: {String(value ?? 0)}
                        </span>
                      ))}
                    </div>
                  </div>
                  <Badge tone={report.format === "pdf" ? "info" : "neutral"}>
                    {report.format}
                  </Badge>
                  <a
                    href={`/api/reports/${report.id}/download`}
                    className="inline-flex items-center gap-1 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs text-fg hover:bg-raised"
                  >
                    <Download size={13} /> Download
                  </a>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <InfoBanner tone="neutral">
        <strong className="font-medium text-fg">Report contents:</strong> operating system,
        CPU, memory, disks, utilization summary, anomalies, reliability events, benchmark
        results and recommendations. PDF layout is generated on the backend with ReportLab.
      </InfoBanner>
    </div>
  );
}
