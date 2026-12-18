"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import {
  Activity,
  AlertTriangle,
  BellRing,
  Database,
  FileText,
  FlaskConical,
  Gauge,
  ListTree,
  Menu,
  Monitor,
  Moon,
  Settings,
  ShieldAlert,
  Sun,
  X,
  Zap,
} from "lucide-react";

import { useApi } from "@/hooks/useApi";
import type { Health } from "@/types";
import { cn } from "@/components/ui";
import { useTheme } from "@/components/ThemeProvider";
import { formatTime } from "@/lib/format";

const NAV = [
  { href: "/", label: "Overview", icon: Gauge },
  { href: "/system", label: "System Information", icon: Monitor },
  { href: "/performance", label: "Performance Monitor", icon: Activity },
  { href: "/processes", label: "Process Analyzer", icon: ListTree },
  { href: "/telemetry", label: "Telemetry History", icon: Database },
  { href: "/anomalies", label: "Anomaly Detection", icon: ShieldAlert },
  { href: "/reliability", label: "Reliability Events", icon: AlertTriangle },
  { href: "/benchmarks", label: "Benchmarking", icon: FlaskConical },
  { href: "/reports", label: "Diagnostic Reports", icon: FileText },
  { href: "/settings", label: "Settings", icon: Settings },
];

function currentLabel(pathname: string): string {
  const match = [...NAV].sort((a, b) => b.href.length - a.href.length).find((item) =>
    item.href === "/" ? pathname === "/" : pathname.startsWith(item.href)
  );
  return match?.label ?? "WindowsPulse";
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const { theme, toggle } = useTheme();
  const health = useApi<Health>("/api/health", { intervalMs: 8000 });
  const online = Boolean(health.data) && !health.error;
  const degraded = health.data?.status === "degraded";
  const windows = health.data?.platform.windows_features;

  const statusColor = health.error
    ? "bg-red-500"
    : degraded
      ? "bg-amber-400"
      : online
        ? "bg-emerald-400"
        : "bg-slate-400";
  const statusLabel = health.error
    ? "Backend offline"
    : degraded
      ? "Degraded"
      : online
        ? "Connected"
        : "Connecting";

  const title = currentLabel(pathname);

  return (
    <div className="min-h-screen">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:bg-surface focus:px-3 focus:py-2 focus:text-sm focus:text-fg"
      >
        Skip to content
      </a>

      {open ? (
        <button
          aria-label="Close navigation"
          className="fixed inset-0 z-30 bg-black/50 lg:hidden"
          onClick={() => setOpen(false)}
        />
      ) : null}

      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-[264px] flex-col border-r border-border bg-surface transition-transform duration-200 lg:translate-x-0",
          open ? "translate-x-0" : "-translate-x-full"
        )}
        aria-label="Primary navigation"
      >
        <div className="flex h-16 items-center justify-between border-b border-border px-4">
          <Link href="/" className="flex items-center gap-2.5" onClick={() => setOpen(false)}>
            <span className="rounded-lg border border-border bg-accent-soft p-2 text-accent">
              <Zap size={17} />
            </span>
            <span>
              <span className="block text-sm font-semibold tracking-tight text-fg">
                WindowsPulse
              </span>
              <span className="block text-[10px] uppercase tracking-[0.14em] text-muted">
                Understand · Diagnose
              </span>
            </span>
          </Link>
          <button
            className="rounded-md p-1.5 text-muted hover:bg-raised hover:text-fg lg:hidden"
            onClick={() => setOpen(false)}
            aria-label="Close menu"
          >
            <X size={18} />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto p-3" aria-label="Sections">
          {NAV.map((item) => {
            const active =
              item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setOpen(false)}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] transition-colors",
                  active
                    ? "border border-border bg-raised font-medium text-fg"
                    : "border border-transparent text-muted hover:bg-raised hover:text-fg"
                )}
              >
                <Icon size={16} className={active ? "text-accent" : ""} />
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="space-y-3 border-t border-border p-3">
          <div className="rounded-lg border border-border bg-raised px-3 py-2.5">
            <div className="flex items-center gap-2 text-[11px] font-medium text-fg">
              <span className={cn("h-1.5 w-1.5 rounded-full", statusColor)} />
              {statusLabel}
              <span className="ml-auto font-mono text-[10px] text-muted">
                {health.data ? `v${health.data.version}` : "—"}
              </span>
            </div>
            <p className="mt-1 text-[10px] leading-relaxed text-muted">
              {health.data
                ? `${health.data.platform.platform} · API and monitor in this process`
                : "Waiting for the local API on port 8000."}
            </p>
          </div>
          <div className="flex items-center justify-between px-1">
            <span className="inline-flex items-center gap-1.5 text-[10px] text-muted">
              <BellRing size={12} /> Monitoring only
            </span>
            <button
              onClick={toggle}
              className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface px-2 py-1 text-[11px] text-muted hover:text-fg"
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
            >
              {theme === "dark" ? <Sun size={13} /> : <Moon size={13} />}
              {theme === "dark" ? "Light" : "Dark"}
            </button>
          </div>
        </div>
      </aside>

      <div className="lg:pl-[264px]">
        <header className="sticky top-0 z-20 border-b border-border bg-bg/85 backdrop-blur">
          <div className="flex h-14 items-center gap-3 px-4 sm:px-6">
            <button
              className="rounded-md border border-border bg-surface p-1.5 text-muted hover:text-fg lg:hidden"
              onClick={() => setOpen(true)}
              aria-label="Open navigation"
            >
              <Menu size={18} />
            </button>
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-fg">{title}</p>
            </div>
            <div className="ml-auto flex items-center gap-2 sm:gap-3">
              {health.data && !windows ? (
                <span className="hidden rounded-md border border-amber-500/30 bg-amber-500/10 px-2 py-1 text-[10px] font-medium uppercase tracking-wide text-amber-600 dark:text-amber-400 sm:inline">
                  Non-Windows host
                </span>
              ) : null}
              {health.data ? (
                <span className="hidden items-center gap-1.5 text-[11px] text-muted md:inline-flex">
                  <span className={cn("h-1.5 w-1.5 rounded-full", statusColor)} />
                  {statusLabel}
                </span>
              ) : null}
              <span className="hidden font-mono text-[11px] text-muted sm:inline">
                {health.data ? formatTime(health.data.server_time) : "—"}
              </span>
              <button
                className="rounded-md border border-border bg-surface p-1.5 text-muted hover:text-fg"
                onClick={toggle}
                aria-label="Toggle theme"
              >
                {theme === "dark" ? <Sun size={15} /> : <Moon size={15} />}
              </button>
            </div>
          </div>
          {health.data && !windows ? (
            <div className="border-t border-amber-500/20 bg-amber-500/5 px-4 py-1.5 text-[11px] text-muted sm:px-6">
              Windows Event Log and Windows registry details are unavailable on this host.
              Live metrics below are real measurements from this machine.
            </div>
          ) : null}
          {health.error ? (
            <div className="border-t border-red-500/20 bg-red-500/5 px-4 py-1.5 text-[11px] text-muted sm:px-6">
              Cannot reach the API: {health.error} Start the backend with{" "}
              <code className="font-mono text-fg">uvicorn app.main:app --port 8000</code>.
            </div>
          ) : null}
        </header>

        <main id="main" className="mx-auto max-w-[1480px] space-y-5 p-4 sm:p-6">
          {children}
        </main>
        <footer className="mx-auto max-w-[1480px] px-4 pb-6 pt-2 text-[10px] text-muted sm:px-6">
          WindowsPulse 1.0.0 · local telemetry · no cloud calls · monitoring never
          terminates processes.
        </footer>
      </div>
    </div>
  );
}
