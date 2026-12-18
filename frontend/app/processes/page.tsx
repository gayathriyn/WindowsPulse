"use client";

import { useEffect, useMemo, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Eye,
  Lock,
  ListTree,
  MemoryStick,
  RefreshCw,
  Search,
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
  Meter,
  PageIntro,
  PanelHeader,
  Skeleton,
  inputClass,
} from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import {
  formatDateTime,
  formatMBtoGB,
  formatNumber,
  formatPercent,
} from "@/lib/format";
import type { ProcessDetail, ProcessList } from "@/types";

type SortKey = "cpu" | "memory" | "name" | "pid";
const PAGE_SIZE = 25;

export default function ProcessesPage() {
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState<SortKey>("cpu");
  const [order, setOrder] = useState<"asc" | "desc">("desc");
  const [runningOnly, setRunningOnly] = useState(false);
  const [offset, setOffset] = useState(0);
  const [selectedPid, setSelectedPid] = useState<number | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(searchInput.trim());
      setOffset(0);
    }, 300);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const listPath = useMemo(() => {
    const query = new URLSearchParams({
      limit: String(PAGE_SIZE),
      offset: String(offset),
      sort_by: sortBy,
      order,
    });
    if (search) query.set("search", search);
    if (runningOnly) query.set("status", "running");
    return `/api/processes?${query.toString()}`;
  }, [offset, sortBy, order, search, runningOnly]);

  const list = useApi<ProcessList>(listPath, { intervalMs: 5000 });
  const detail = useApi<ProcessDetail>(
    selectedPid !== null ? `/api/processes/${selectedPid}` : null,
    { intervalMs: 5000 }
  );

  const changeSort = (key: SortKey) => {
    if (key === sortBy) {
      setOrder((value) => (value === "desc" ? "asc" : "desc"));
    } else {
      setSortBy(key);
      setOrder(key === "name" || key === "pid" ? "asc" : "desc");
    }
    setOffset(0);
  };

  const total = list.data?.total ?? 0;
  const start = total === 0 ? 0 : offset + 1;
  const end = Math.min(offset + PAGE_SIZE, total);

  return (
    <div className="space-y-5">
      <PageIntro
        title="Process analyzer"
        description="Live process list with CPU, memory, threads and status. Read-only by design: WindowsPulse never ends processes or changes their priority."
        action={
          <Button size="sm" onClick={list.refresh} disabled={list.refreshing}>
            <RefreshCw size={13} className={list.refreshing ? "animate-spin" : ""} /> Refresh
          </Button>
        }
      />

      <InfoBanner tone="info">
        <strong className="font-medium text-fg">Read-only monitoring.</strong> CPU usage per
        process is calculated from CPU-time deltas between samples, so a newly started
        process shows 0.0% until the next refresh. Protected system processes report
        “access denied” for some fields and are never modified.
      </InfoBanner>

      <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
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
                placeholder="Search by name or PID"
                className={`${inputClass} pl-9`}
                aria-label="Search processes"
              />
            </div>
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-border bg-surface px-3 py-2 text-xs text-muted">
              <input
                type="checkbox"
                checked={runningOnly}
                onChange={(event) => {
                  setRunningOnly(event.target.checked);
                  setOffset(0);
                }}
                className="h-3.5 w-3.5 accent-[var(--accent)]"
              />
              Running only
            </label>
            <span className="text-[11px] text-muted">{total} processes</span>
          </div>

          {list.error && !list.data ? (
            <ErrorState message={list.error} retry={list.refresh} />
          ) : list.loading && !list.data ? (
            <LoadingPanel rows={8} />
          ) : !list.data?.items.length ? (
            <EmptyState
              icon={ListTree}
              title="No processes match"
              description="Clear the search, turn off the running-only filter, or refresh the list."
            />
          ) : (
            <>
              {list.error ? (
                <div className="border-b border-amber-500/20 bg-amber-500/5 px-4 py-2 text-[11px] text-muted">
                  Refresh failed: {list.error} Showing the last successful list.
                </div>
              ) : null}
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border bg-raised/60 text-[10px] uppercase tracking-wider text-muted">
                    <tr>
                      <th className="w-20 px-4 py-2.5 font-medium">
                        <button
                          className="inline-flex items-center gap-1 hover:text-fg"
                          onClick={() => changeSort("pid")}
                        >
                          PID
                          {sortBy === "pid" ? (
                            order === "desc" ? (
                              <ArrowDown size={11} />
                            ) : (
                              <ArrowUp size={11} />
                            )
                          ) : null}
                        </button>
                      </th>
                      <th className="px-1 py-2.5 font-medium">
                        <button
                          className="inline-flex items-center gap-1 hover:text-fg"
                          onClick={() => changeSort("name")}
                        >
                          Process
                          {sortBy === "name" ? (
                            order === "desc" ? (
                              <ArrowDown size={11} />
                            ) : (
                              <ArrowUp size={11} />
                            )
                          ) : null}
                        </button>
                      </th>
                      <th className="w-36 px-4 py-2.5 font-medium">
                        <button
                          className="inline-flex items-center gap-1 hover:text-fg"
                          onClick={() => changeSort("cpu")}
                        >
                          CPU
                          {sortBy === "cpu" ? (
                            order === "desc" ? (
                              <ArrowDown size={11} />
                            ) : (
                              <ArrowUp size={11} />
                            )
                          ) : null}
                        </button>
                      </th>
                      <th className="w-36 px-4 py-2.5 font-medium">
                        <button
                          className="inline-flex items-center gap-1 hover:text-fg"
                          onClick={() => changeSort("memory")}
                        >
                          Memory
                          {sortBy === "memory" ? (
                            order === "desc" ? (
                              <ArrowDown size={11} />
                            ) : (
                              <ArrowUp size={11} />
                            )
                          ) : null}
                        </button>
                      </th>
                      <th className="w-20 px-4 py-2.5 font-medium">Threads</th>
                      <th className="w-24 px-4 py-2.5 font-medium">Status</th>
                      <th className="w-24 px-4 py-2.5 font-medium">Details</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {list.data.items.map((item) => (
                      <tr
                        key={`${item.pid}-${item.name}`}
                        className={
                          selectedPid === item.pid
                            ? "bg-accent-soft/60"
                            : "hover:bg-raised/50"
                        }
                      >
                        <td className="px-4 py-2.5 font-mono text-[11px] text-muted">
                          {item.pid}
                        </td>
                        <td className="px-1 py-2.5">
                          <div className="flex items-center gap-1.5">
                            <span className="max-w-[260px] truncate font-medium text-fg">
                              {item.name}
                            </span>
                            {item.is_critical ? (
                              <span title="Protected system process">
                                <Lock size={11} className="text-amber-500" />
                              </span>
                            ) : null}
                            {item.access_denied ? (
                              <Badge tone="warning" className="px-1.5 py-0 text-[9px]">
                                limited
                              </Badge>
                            ) : null}
                          </div>
                        </td>
                        <td className="px-4 py-2.5">
                          <div className="flex items-center gap-2">
                            <Meter
                              className="w-14"
                              value={item.cpu_percent}
                              tone="info"
                            />
                            <span className="tabular font-mono text-[11px] text-fg">
                              {formatPercent(item.cpu_percent)}
                            </span>
                          </div>
                        </td>
                        <td className="px-4 py-2.5">
                          <span className="tabular whitespace-nowrap font-mono text-[11px] text-fg">
                            {formatMBtoGB(item.memory_mb)}
                          </span>
                          <span className="ml-1 whitespace-nowrap text-[10px] text-muted">
                            {item.memory_percent !== null
                              ? `(${formatNumber(item.memory_percent, 1)}%)`
                              : ""}
                          </span>
                        </td>
                        <td className="px-4 py-2.5 font-mono text-[11px] text-muted">
                          {item.num_threads ?? "—"}
                        </td>
                        <td className="px-4 py-2.5 text-[11px] capitalize text-muted">
                          {item.status ?? "—"}
                        </td>
                        <td className="px-4 py-2.5">
                          <Button
                            size="sm"
                            variant="ghost"
                            className="px-1.5 py-1"
                            onClick={() => setSelectedPid(item.pid)}
                          >
                            <Eye size={12} /> View
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-4 py-2.5 text-[11px] text-muted">
                <span>
                  Showing {start}–{end} of {total}
                  {list.data.access_denied_count
                    ? ` · ${list.data.access_denied_count} with limited access`
                    : ""}
                </span>
                <div className="flex items-center gap-1">
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={offset === 0}
                    onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                  >
                    <ChevronLeft size={13} /> Previous
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={end >= total}
                    onClick={() => setOffset(offset + PAGE_SIZE)}
                  >
                    Next <ChevronRight size={13} />
                  </Button>
                </div>
              </div>
            </>
          )}
        </Card>

        <Card className="h-fit">
          <PanelHeader
            title="Process details"
            subtitle={selectedPid !== null ? `PID ${selectedPid}` : "Select a process from the list"}
            icon={MemoryStick}
            action={
              selectedPid !== null ? (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => setSelectedPid(null)}
                >
                  Clear
                </Button>
              ) : null
            }
          />
          {selectedPid === null ? (
            <EmptyState
              icon={Cpu}
              title="No process selected"
              description="Select View in the table to inspect the executable path, start time, user, threads and full metric set."
            />
          ) : detail.loading && !detail.data ? (
            <div className="space-y-3 p-4">
              <Skeleton className="h-6 w-2/3" />
              <Skeleton className="h-4" />
              <Skeleton className="h-4" />
              <Skeleton className="h-20" />
            </div>
          ) : detail.error ? (
            <ErrorState message={detail.error} retry={detail.refresh} />
          ) : detail.data ? (
            <div className="space-y-3 p-4">
              <div>
                <p className="break-all text-sm font-semibold text-fg">
                  {detail.data.process.name}
                </p>
                <p className="mt-0.5 font-mono text-[11px] text-muted">
                  PID {detail.data.process.pid} · {detail.data.process.status ?? "unknown"}
                </p>
              </div>
              {detail.data.process.is_critical ? (
                <InfoBanner tone="warning">
                  This is a protected Windows process. It is never a valid target for
                  termination, and WindowsPulse offers no such action.
                </InfoBanner>
              ) : null}
              <dl className="divide-y divide-border rounded-lg border border-border text-xs">
                {[
                  ["CPU", formatPercent(detail.data.process.cpu_percent)],
                  ["Memory", formatMBtoGB(detail.data.process.memory_mb)],
                  [
                    "Memory share",
                    detail.data.process.memory_percent !== null
                      ? `${formatNumber(detail.data.process.memory_percent, 2)}%`
                      : "—",
                  ],
                  ["Threads", detail.data.process.num_threads ?? "—"],
                  ["Started", formatDateTime(detail.data.process.started_at)],
                  ["User", detail.data.process.username ?? "—"],
                ].map(([label, value]) => (
                  <div key={label} className="flex justify-between gap-3 px-3 py-2">
                    <dt className="text-muted">{label}</dt>
                    <dd className="text-right font-mono text-[11px] text-fg">{value}</dd>
                  </div>
                ))}
              </dl>
              <div>
                <p className="text-[10px] uppercase tracking-wider text-muted">Executable</p>
                <p className="mt-1 break-all rounded-md border border-border bg-raised px-2 py-1.5 font-mono text-[10px] text-muted">
                  {detail.data.process.exe ?? "Path unavailable (access denied or protected)"}
                </p>
              </div>
              {detail.data.notes.length ? (
                <ul className="space-y-1.5">
                  {detail.data.notes.map((note) => (
                    <li key={note} className="flex gap-1.5 text-[11px] leading-relaxed text-muted">
                      <ShieldCheck size={12} className="mt-0.5 shrink-0" /> {note}
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : null}
        </Card>
      </div>
    </div>
  );
}
