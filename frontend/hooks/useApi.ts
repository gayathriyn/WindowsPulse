"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "@/services/api";

interface Options {
  intervalMs?: number;
  enabled?: boolean;
}

interface Result<T> {
  data: T | null;
  error: string | null;
  loading: boolean;
  refresh: () => void;
  lastUpdated: Date | null;
  refreshing: boolean;
}

/**
 * Small polling hook. It cancels in-flight requests on unmount or path change,
 * keeps the previous data while refreshing, and never polls a hidden tab twice.
 */
export function useApi<T>(path: string | null, options: Options = {}): Result<T> {
  const { intervalMs, enabled = true } = options;
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(Boolean(path && enabled));
  const [refreshing, setRefreshing] = useState(false);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [tick, setTick] = useState(0);
  const dataRef = useRef<T | null>(null);

  const refresh = useCallback(() => setTick((value) => value + 1), []);

  useEffect(() => {
    dataRef.current = data;
  }, [data]);

  useEffect(() => {
    if (!path || !enabled) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    let inFlight = false;
    const controller = new AbortController();

    const load = async () => {
      // Skip a poll tick while a request is still running, so slow responses
      // never stack up queued requests on the same hook.
      if (inFlight || cancelled) return;
      inFlight = true;
      if (dataRef.current === null) setLoading(true);
      else setRefreshing(true);
      try {
        const response = await fetch(path, {
          cache: "no-store",
          signal: controller.signal,
        });
        if (!response.ok) {
          let detail = `Request failed with status ${response.status}.`;
          try {
            const payload = await response.json();
            if (typeof payload?.detail === "string") detail = payload.detail;
            else if (Array.isArray(payload?.detail)) detail = "Invalid request parameters.";
          } catch {
            /* response had no JSON body */
          }
          throw new ApiError(detail, response.status);
        }
        const payload = (await response.json()) as T;
        if (cancelled) return;
        setData(payload);
        setError(null);
        setLastUpdated(new Date());
      } catch (err) {
        if (cancelled || (err instanceof DOMException && err.name === "AbortError")) return;
        setError(err instanceof Error ? err.message : "Unknown request error.");
      } finally {
        inFlight = false;
        if (!cancelled) {
          setLoading(false);
          setRefreshing(false);
        }
      }
    };

    void load();
    let timer: ReturnType<typeof setInterval> | undefined;
    if (intervalMs && intervalMs > 0) {
      timer = setInterval(() => {
        if (typeof document !== "undefined" && document.visibilityState === "hidden") return;
        void load();
      }, intervalMs);
    }
    return () => {
      cancelled = true;
      controller.abort();
      if (timer) clearInterval(timer);
    };
  }, [path, intervalMs, enabled, tick]);

  return { data, error, loading, refresh, lastUpdated, refreshing };
}
