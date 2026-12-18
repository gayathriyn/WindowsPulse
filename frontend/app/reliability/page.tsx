"use client";

import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  DownloadCloud,
  Info,
  RefreshCw,
  Search,
  ShieldAlert,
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
import { formatDateTime, humanizeKey } from "@/lib/format";
import { api } from "@/services/api";
import type { ReliabilityList, ReliabilityStatus } from "@/types";

function severityTone(severity: string) {
  if (severity === "critical") return "danger" as const;
  if (severity === "error") return "danger" as const;
  if (severity === "warning") return "warning" as const;
  return "info" as const;
}

export default function ReliabilityPage() {
  const [severity, setSeverity] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [importing, setImporting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [importError, setImportError] = useState<string | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => setSearch(searchInput.trim()), 300);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const status = useApi<ReliabilityStatus>("/api/reliability/status");
  const path = useMemo(() => {
    const query = new URLSearchParams({ limit: "25" });
    if (severity) query.set("severity", severity);
    if (search) query.set("search", search);
    if (start) query.set("start", new Date(`${start}T00:00:00`).toISOString());
    if (end) query.set("end", new Date(`${end}T23:59:59`).toISOString());
    return `/api/reliability/events?${query.toString()}`;
  }, [severity, search, start, end]);

  const events = useApi<ReliabilityList>(path);

  const runImport = async () => {
    setImporting(true);
    setImportError(null);
    setMessage(null);
    try {
      const result = await api.refreshReliability();
      setMessage(
        result.messages.join(" ") ||
          `Imported ${result.imported} events from ${result.scanned} scanned.`
      );
      status.refresh();
      events.refresh();
    } catch (err) {
      setImportError(err instanceof Error ? err.message : "Import failed.");
    } finally {
      setImporting(false);
    }
  };

  const supported = status.data?.supported ?? false;

  return (
    <div className="space-y-5">
      <PageIntro
        title="Reliability events"
        description="System and Application events imported from the Windows Event Log, with plain-language explanations for common reliability IDs."
        action={
          <Button
            size="sm"
            variant="primary"
            onClick={runImport}
            disabled={importing || !supported}
          >
            <DownloadCloud size={13} className={importing ? "animate-pulse" : ""} />
            {importing ? "Importing…" : "Import events"}
          </Button>
        }
      />

      {status.data ? (
        <InfoBanner
          tone={
            supported
              ? (status.data.stored_events ? "success" : "info")
              : "warning"
          }
        >
          <strong className="font-medium text-fg">
            {supported ? "Event Log available." : "Event Log unavailable."}
          </strong>{" "}
          {status.data.message}{" "}
          {status.data.last_import_at
            ? `Last import: ${formatDateTime(status.data.last_import_at)}.`
            : "No import has run yet."}
        </InfoBanner>
      ) : null}

      {message ? <InfoBanner tone="success">{message}</InfoBanner> : null}
      {importError ? <InfoBanner tone="danger">{importError}</InfoBanner> : null}

      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b border-border px-4 py-3">
          <div className="relative min-w-[200px] flex-1">
            <Search
              size={14}
              className="pointer-events-none absolute left-3 top-2.5 text-muted"
            />
            <input
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder="Search descriptions, sources or explanations"
              className={`${inputClass} pl-9`}
              aria-label="Search events"
            />
          </div>
          <select
            value={severity}
            onChange={(event) => setSeverity(event.target.value)}
            className="rounded-lg border border-border bg-surface px-2.5 py-2 text-xs text-fg"
            aria-label="Filter by severity"
          >
            <option value="">All severities</option>
            <option value="critical">Critical</option>
            <option value="error">Error</option>
            <option value="warning">Warning</option>
            <option value="information">Information</option>
          </select>
          <input
            type="date"
            value={start}
            onChange={(event) => setStart(event.target.value)}
            className="rounded-lg border border-border bg-surface px-2.5 py-2 text-xs text-fg"
            aria-label="Start date"
          />
          <span className="text-xs text-muted">to</span>
          <input
            type="date"
            value={end}
            onChange={(event) => setEnd(event.target.value)}
            className="rounded-lg border border-border bg-surface px-2.5 py-2 text-xs text-fg"
            aria-label="End date"
          />
          <Button
            size="sm"
            variant="ghost"
            onClick={events.refresh}
            aria-label="Refresh event list"
          >
            <RefreshCw size={13} />
          </Button>
        </div>

        {events.loading && !events.data ? (
          <LoadingPanel rows={7} />
        ) : events.error && !events.data ? (
          <ErrorState message={events.error} retry={events.refresh} />
        ) : !events.data?.items.length ? (
          <EmptyState
            icon={ShieldAlert}
            title="No events stored"
            description={
              supported
                ? "Use Import events to read the newest System and Application entries. Imported events are de-duplicated by log record number."
                : "WindowsPulse does not invent events. Run it on Windows 10 or 11 to import the real Event Log."
            }
          />
        ) : (
          <ul className="divide-y divide-border">
            {events.data.items.map((event) => (
              <li key={event.id} className="px-4 py-3 sm:px-5">
                <details className="group">
                  <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2">
                    <Badge tone={severityTone(event.severity)}>{event.severity}</Badge>
                    <span className="font-mono text-[11px] text-muted">
                      {event.log_name} · {event.event_id}
                    </span>
                    <span className="text-[13px] font-medium text-fg">{event.source}</span>
                    <span className="ml-auto flex items-center gap-1 text-[10px] text-muted">
                      {formatDateTime(event.timestamp)}
                      <ChevronDown
                        size={13}
                        className="transition-transform group-open:rotate-180"
                      />
                    </span>
                  </summary>
                  <div className="mt-2.5 space-y-2 border-l-2 border-border pl-3">
                    <p className="whitespace-pre-wrap break-words text-xs leading-relaxed text-muted">
                      {event.description}
                    </p>
                    {event.explanation ? (
                      <div className="rounded-md border border-border bg-raised px-3 py-2">
                        <p className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-wider text-muted">
                          <Info size={11} /> Diagnostic note
                        </p>
                        <p className="mt-1 text-xs leading-relaxed text-fg">
                          {event.explanation}
                        </p>
                      </div>
                    ) : null}
                    <p className="font-mono text-[10px] text-muted">
                      Record {event.record_number ?? "—"} · category {humanizeKey(event.category)}
                    </p>
                  </div>
                </details>
              </li>
            ))}
          </ul>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-4 py-2.5 text-[11px] text-muted">
          <span>
            {events.data?.total ?? 0} matching events · {events.data?.stored_total ?? 0} stored
          </span>
          {events.data?.note ? (
            <span className="flex items-center gap-1 text-amber-500">
              <AlertTriangle size={11} /> {events.data.note}
            </span>
          ) : null}
        </div>
      </Card>

      <InfoBanner tone="neutral">
        Event logs can be large. WindowsPulse reads the newest entries from the System and
        Application channels only, caps each import, and keeps access-denied or missing-log
        conditions as visible messages. It never fabricates an event.
      </InfoBanner>
    </div>
  );
}
