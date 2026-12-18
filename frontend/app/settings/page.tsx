"use client";

import { useEffect, useState } from "react";
import { Check, RotateCcw, Save, Settings as SettingsIcon, ShieldCheck } from "lucide-react";

import {
  Badge,
  Button,
  Card,
  ErrorState,
  InfoBanner,
  LoadingPanel,
  PageIntro,
  PanelHeader,
  inputClass,
} from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import { humanizeKey } from "@/lib/format";
import { api } from "@/services/api";
import type { AppSettings } from "@/types";

const THRESHOLD_HINTS: Record<string, string> = {
  cpu_high_percent: "Average CPU percent that counts as sustained high load.",
  cpu_sustained_samples: "Samples averaged before the sustained CPU rule can fire.",
  cpu_spike_delta: "CPU percentage-point jump above the recent baseline.",
  memory_high_percent: "Average memory percent for the memory pressure rule.",
  low_memory_mb: "Available memory floor in megabytes.",
  low_disk_percent: "Free space percent floor on the system volume.",
  network_change_ratio: "How many times the baseline throughput counts as a change.",
  anomaly_cooldown_minutes: "Minutes before the same rule can create a new finding.",
};

export default function SettingsPage() {
  const { data, error, loading, refresh } = useApi<AppSettings>("/api/settings");
  const [interval, setInterval] = useState(2);
  const [retention, setRetention] = useState(72);
  const [thresholds, setThresholds] = useState<Record<string, number>>({});
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  useEffect(() => {
    if (!data) return;
    setInterval(data.sampling_interval_seconds);
    setRetention(data.retention_hours);
    setThresholds(data.thresholds);
  }, [data]);

  const save = async () => {
    setSaving(true);
    setMessage(null);
    setSaveError(null);
    try {
      await api.saveSettings({
        sampling_interval_seconds: interval,
        retention_hours: retention,
        thresholds,
      });
      setMessage("Settings saved. The monitor reads the new interval on its next cycle.");
      refresh();
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : "Saving settings failed.");
    } finally {
      setSaving(false);
    }
  };

  const reset = () => {
    if (!data) return;
    setInterval(data.sampling_interval_seconds);
    setRetention(data.retention_hours);
    setThresholds(data.thresholds);
    setMessage(null);
    setSaveError(null);
  };

  return (
    <div className="space-y-5">
      <PageIntro
        title="Settings"
        description="Collection cadence, retention and anomaly thresholds. Values are stored in the application_settings table and apply without a restart."
        action={
          data ? (
            <div className="flex items-center gap-2">
              <Button size="sm" variant="ghost" onClick={reset} disabled={saving}>
                <RotateCcw size={13} /> Reset form
              </Button>
              <Button size="sm" variant="primary" onClick={save} disabled={saving}>
                <Save size={13} /> {saving ? "Saving…" : "Save settings"}
              </Button>
            </div>
          ) : null
        }
      />

      {message ? <InfoBanner tone="success">{message}</InfoBanner> : null}
      {saveError ? <InfoBanner tone="danger">{saveError}</InfoBanner> : null}

      {loading && !data ? (
        <Card>
          <LoadingPanel rows={8} />
        </Card>
      ) : error && !data ? (
        <Card>
          <ErrorState message={error} retry={refresh} />
        </Card>
      ) : data ? (
        <div className="grid gap-4 xl:grid-cols-2">
          <Card>
            <PanelHeader
              title="Collection"
              icon={SettingsIcon}
              subtitle="Monitoring engine behavior"
            />
            <div className="space-y-4 p-4 sm:p-5">
              <div className="space-y-1.5">
                <label htmlFor="sampling" className="text-xs font-medium text-fg">
                  Sampling interval (seconds)
                </label>
                <input
                  id="sampling"
                  type="number"
                  min={0.5}
                  max={60}
                  step={0.5}
                  value={interval}
                  onChange={(event) => setInterval(Number(event.target.value))}
                  className={inputClass}
                />
                <p className="text-[11px] text-muted">
                  Default 2 seconds. Lower values increase detail and database growth. The
                  monitor never samples faster than every 0.5 seconds.
                </p>
              </div>
              <div className="space-y-1.5">
                <label htmlFor="retention" className="text-xs font-medium text-fg">
                  Retention (hours)
                </label>
                <input
                  id="retention"
                  type="number"
                  min={1}
                  max={8760}
                  value={retention}
                  onChange={(event) => setRetention(Number(event.target.value))}
                  className={inputClass}
                />
                <p className="text-[11px] text-muted">
                  Default 72 hours. Cleanup removes expired metric rows, process snapshots
                  and anomaly findings. Generated report files are kept.
                </p>
              </div>
              <div className="rounded-lg border border-border bg-raised p-3 text-[11px] leading-relaxed text-muted">
                Changing the interval applies on the next monitor loop. It does not restart
                the API or interrupt stored history.
              </div>
            </div>
          </Card>

          <Card>
            <PanelHeader
              title="Platform"
              icon={ShieldCheck}
              subtitle="What this host supports"
            />
            <div className="space-y-3 p-4 text-xs sm:p-5">
              <div className="flex items-center justify-between">
                <span className="text-muted">Host platform</span>
                <Badge tone="neutral">{data.platform.platform}</Badge>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-muted">Windows APIs</span>
                <Badge tone={data.platform.windows_features ? "success" : "warning"}>
                  {data.platform.windows_features ? "Available" : "Unavailable"}
                </Badge>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-muted">Event Log import</span>
                <Badge tone={data.platform.event_log ? "success" : "warning"}>
                  {data.platform.event_log ? "Available" : "Unavailable"}
                </Badge>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-muted">Process termination</span>
                <Badge tone="neutral">Read-only</Badge>
              </div>
              <InfoBanner tone="neutral">{data.platform.message}</InfoBanner>
              <p className="text-[11px] leading-relaxed text-muted">
                WindowsPulse requires no administrator rights for normal monitoring. Some
                process fields and logs may be protected; those cases are reported, not
                bypassed.
              </p>
            </div>
          </Card>

          <Card className="xl:col-span-2">
            <PanelHeader
              title="Anomaly thresholds"
              icon={SettingsIcon}
              subtitle="Rule inputs used by the detection engine"
            />
            <div className="grid gap-4 p-4 sm:grid-cols-2 sm:p-5 xl:grid-cols-4">
              {Object.entries(thresholds).map(([key, value]) => (
                <div key={key} className="space-y-1.5">
                  <label htmlFor={`threshold-${key}`} className="text-xs font-medium text-fg">
                    {humanizeKey(key)}
                  </label>
                  <input
                    id={`threshold-${key}`}
                    type="number"
                    min={0}
                    step={key.includes("samples") ? 1 : 0.5}
                    value={value}
                    onChange={(event) =>
                      setThresholds((current) => ({
                        ...current,
                        [key]: Number(event.target.value),
                      }))
                    }
                    className={inputClass}
                  />
                  <p className="text-[10px] leading-relaxed text-muted">
                    {THRESHOLD_HINTS[key] ?? "Detection threshold."}
                  </p>
                </div>
              ))}
            </div>
            <div className="border-t border-border px-4 py-3 text-[10px] text-muted sm:px-5">
              Higher thresholds create fewer findings. Lower them only when you understand the
              extra noise. The cooldown prevents the same rule from repeating within the
              configured window.
            </div>
          </Card>
        </div>
      ) : null}

      {data ? (
        <p className="flex items-center gap-1.5 text-[10px] text-muted">
          <Check size={11} /> Changes are validated by the API. Unknown threshold keys and
          out-of-range values are rejected with HTTP 422.
        </p>
      ) : null}
    </div>
  );
}
