import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { useApi } from "@/hooks/useApi";
import {
  EmptyState,
  ErrorState,
  LoadingPanel,
  StatCard,
} from "@/components/ui";

function ApiHarness({ path = "/api/test" }: { path?: string }) {
  const { data, error, loading } = useApi<{ value: string }>(path);
  if (loading) return <LoadingPanel rows={2} />;
  if (error) return <ErrorState message={error} />;
  return <p>{data?.value}</p>;
}

describe("shared states", () => {
  it("renders an accessible loading skeleton", () => {
    render(<LoadingPanel rows={3} />);
    expect(screen.getByLabelText("Loading data")).toHaveAttribute("aria-busy", "true");
  });

  it("renders an error with a working retry button", async () => {
    const retry = vi.fn();
    render(
      <ErrorState title="Monitor failed" message="The API is offline." retry={retry} />
    );
    expect(screen.getByText("Monitor failed")).toBeInTheDocument();
    expect(screen.getByText("The API is offline.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /retry/i }));
    expect(retry).toHaveBeenCalledTimes(1);
  });

  it("renders an empty state with a clear message", () => {
    render(
      <EmptyState title="No events" description="Nothing has been imported." />
    );
    expect(screen.getByText("No events")).toBeInTheDocument();
    expect(screen.getByText("Nothing has been imported.")).toBeInTheDocument();
  });

  it("shows a stat value and hint", () => {
    render(
      <StatCard label="CPU utilization" value="32.4" unit="%" hint="Normal load" />
    );
    expect(screen.getByText("CPU utilization")).toBeInTheDocument();
    expect(screen.getByText("32.4")).toBeInTheDocument();
    expect(screen.getByText("Normal load")).toBeInTheDocument();
  });
});

describe("useApi", () => {
  it("shows loading first, then the fetched value", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({ value: "live data" }),
      })
    );
    render(<ApiHarness />);
    expect(screen.getByLabelText("Loading data")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("live data")).toBeInTheDocument());
  });

  it("surfaces an API error message", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 503,
        json: async () => ({ detail: "The database is temporarily unavailable." }),
      })
    );
    render(<ApiHarness />);
    await waitFor(() =>
      expect(
        screen.getByText("The database is temporarily unavailable.")
      ).toBeInTheDocument()
    );
  });

  it("does not fetch when disabled", () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    render(<ApiHarness path="" />);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("does not stack overlapping poll requests", async () => {
    vi.useFakeTimers();
    try {
      const pending = new Promise<never>(() => undefined);
      const fetchSpy = vi.fn().mockReturnValue(pending);
      vi.stubGlobal("fetch", fetchSpy);
      function PollingHarness() {
        useApi<{ value: string }>("/api/slow", { intervalMs: 1000 });
        return <p>polling</p>;
      }
      render(<PollingHarness />);
      expect(fetchSpy).toHaveBeenCalledTimes(1);
      await vi.advanceTimersByTimeAsync(3500);
      expect(fetchSpy).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
    }
  });
});
