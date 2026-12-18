import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import ProcessesPage from "@/app/processes/page";
import { ThemeProvider, useTheme } from "@/components/ThemeProvider";
import { Badge, InfoBanner, Meter } from "@/components/ui";
import {
  formatBytes,
  formatKbps,
  formatMBtoGB,
  formatNumber,
  formatPercent,
  formatUptime,
  humanizeKey,
  toneForPercent,
} from "@/lib/format";

const PLATFORM = {
  platform: "linux",
  windows_features: false,
  event_log: false,
  process_termination: false,
  message: "Non-Windows host in tests.",
};

const PROCESS_LIST = {
  items: [
    {
      pid: 1234,
      name: "python.exe",
      cpu_percent: 12.5,
      memory_mb: 512,
      memory_percent: 3.2,
      num_threads: 4,
      status: "running",
      started_at: "2026-01-01T00:00:00Z",
      username: "tester",
      exe: null,
      access_denied: false,
      is_critical: false,
    },
    {
      pid: 2222,
      name: "lsass.exe",
      cpu_percent: 0,
      memory_mb: 64,
      memory_percent: 0.4,
      num_threads: 8,
      status: "running",
      started_at: null,
      username: null,
      exe: null,
      access_denied: true,
      is_critical: true,
    },
  ],
  total: 2,
  limit: 25,
  offset: 0,
  sort_by: "cpu",
  order: "desc",
  platform: PLATFORM,
  access_denied_count: 1,
};

const PROCESS_DETAIL = {
  process: { ...PROCESS_LIST.items[0], exe: "C:/Python/python.exe" },
  notes: ["CPU usage is measured between two collections."],
  platform: PLATFORM,
};

afterEach(() => {
  vi.unstubAllGlobals();
  window.localStorage.clear();
  document.documentElement.classList.remove("dark");
});

function ThemeHarness() {
  const { theme, toggle } = useTheme();
  return (
    <button onClick={toggle} aria-label={`theme ${theme}`}>
      {theme}
    </button>
  );
}

describe("ThemeProvider", () => {
  it("toggles the html class and persists the choice", async () => {
    render(
      <ThemeProvider>
        <ThemeHarness />
      </ThemeProvider>
    );
    expect(await screen.findByRole("button", { name: "theme dark" })).toBeInTheDocument();
    expect(document.documentElement.classList.contains("dark")).toBe(true);

    await userEvent.click(screen.getByRole("button", { name: "theme dark" }));
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    expect(window.localStorage.getItem("wp-theme")).toBe("light");
    expect(screen.getByRole("button", { name: "theme light" })).toBeInTheDocument();
  });

  it("restores the stored light theme on mount", async () => {
    window.localStorage.setItem("wp-theme", "light");
    render(
      <ThemeProvider>
        <ThemeHarness />
      </ThemeProvider>
    );
    expect(await screen.findByRole("button", { name: "theme light" })).toBeInTheDocument();
    expect(document.documentElement.classList.contains("dark")).toBe(false);
  });

  it("defaults to dark with an empty storage", async () => {
    render(
      <ThemeProvider>
        <ThemeHarness />
      </ThemeProvider>
    );
    expect(await screen.findByRole("button", { name: "theme dark" })).toBeInTheDocument();
  });
});

describe("ui primitives", () => {
  it("renders badges, banners and meters with bounded width", () => {
    render(
      <div>
        <Badge tone="warning">limited</Badge>
        <InfoBanner tone="danger">Something failed</InfoBanner>
        <Meter value={150} tone="danger" />
        <Meter value={-20} tone="info" />
      </div>
    );
    expect(screen.getByText("limited")).toBeInTheDocument();
    expect(screen.getByText("Something failed")).toBeInTheDocument();
    const fills = document.querySelectorAll(".h-full.rounded-full");
    expect(fills[0]).toHaveStyle({ width: "100%" });
    expect(fills[1]).toHaveStyle({ width: "0%" });
  });
});

describe("format helpers", () => {
  it("formats numbers, percents, bytes and uptime", () => {
    expect(formatNumber(null)).toBe("—");
    expect(formatNumber(1234.5, 1)).toMatch(/1,234\.5/);
    expect(formatPercent(42.123, 1)).toBe("42.1%");
    expect(formatMBtoGB(2048)).toBe("2.0 GB");
    expect(formatKbps(2048)).toBe("2.0 MB/s");
    expect(formatKbps(512)).toBe("512 KB/s");
    expect(formatKbps(null)).toBe("—");
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2.0 KB");
    expect(formatBytes(5 * 1024 * 1024)).toBe("5.0 MB");
    expect(formatUptime(0)).toBe("0m");
    expect(formatUptime(59)).toBe("0m");
    expect(formatUptime(60)).toBe("1m");
    expect(formatUptime(3600)).toBe("1h 0m");
    expect(formatUptime(90061)).toBe("1d 1h 1m");
    expect(formatUptime(null)).toBe("—");
  });

  it("humanizes keys and maps percent tones", () => {
    expect(humanizeKey("cpu_high_percent")).toBe("Cpu High Percent");
    expect(toneForPercent(null)).toBe("neutral");
    expect(toneForPercent(0)).toBe("success");
    expect(toneForPercent(74.9)).toBe("success");
    expect(toneForPercent(75)).toBe("warning");
    expect(toneForPercent(89.9)).toBe("warning");
    expect(toneForPercent(90)).toBe("danger");
  });
});

describe("ProcessesPage component", () => {
  function mockFetch() {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.startsWith("/api/processes/")) {
        return { ok: true, status: 200, json: async () => PROCESS_DETAIL };
      }
      return { ok: true, status: 200, json: async () => PROCESS_LIST };
    });
    vi.stubGlobal("fetch", fetchMock);
    return fetchMock;
  }

  it("renders process rows and marks protected processes", async () => {
    mockFetch();
    render(<ProcessesPage />);
    expect(await screen.findByText("python.exe")).toBeInTheDocument();
    expect(screen.getByText("lsass.exe")).toBeInTheDocument();
    expect(screen.getByText("limited")).toBeInTheDocument();
    expect(screen.getByText(/Showing 1–2 of 2/)).toBeInTheDocument();
  });

  it("debounces the search and changes the request query", async () => {
    const fetchMock = mockFetch();
    render(<ProcessesPage />);
    await screen.findByText("python.exe");
    const search = screen.getByLabelText("Search processes");
    await userEvent.type(search, "1234");
    await waitFor(
      () => {
        const urls = fetchMock.mock.calls.map(([url]) => String(url));
        expect(urls.some((url) => url.includes("/api/processes?") && url.includes("search=1234"))).toBe(true);
      },
      { timeout: 2000 }
    );
  });

  it("requests a new sort order when a column header is clicked", async () => {
    const fetchMock = mockFetch();
    render(<ProcessesPage />);
    await screen.findByText("python.exe");
    await userEvent.click(screen.getByRole("button", { name: /memory/i }));
    await waitFor(() => {
      const urls = fetchMock.mock.calls.map(([url]) => String(url));
      expect(urls.some((url) => url.includes("sort_by=memory") && url.includes("order=desc"))).toBe(true);
    });
  });

  it("opens the detail panel and shows notes and executable path", async () => {
    mockFetch();
    render(<ProcessesPage />);
    await screen.findByText("python.exe");
    await userEvent.click(screen.getAllByRole("button", { name: /view/i })[0]);
    expect(await screen.findByText("C:/Python/python.exe")).toBeInTheDocument();
    expect(
      screen.getByText("CPU usage is measured between two collections.")
    ).toBeInTheDocument();
  });

  it("shows an error state with retry when the list request fails", async () => {
    const fetchMock = vi.fn(async () => ({
      ok: false,
      status: 503,
      json: async () => ({ detail: "The database is temporarily unavailable." }),
    }));
    vi.stubGlobal("fetch", fetchMock);
    render(<ProcessesPage />);
    expect(
      await screen.findByText("The database is temporarily unavailable.")
    ).toBeInTheDocument();
    const calls = fetchMock.mock.calls.length;
    await userEvent.click(screen.getByRole("button", { name: /retry/i }));
    expect(fetchMock.mock.calls.length).toBeGreaterThan(calls);
  });
});
