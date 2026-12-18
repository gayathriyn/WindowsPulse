import { expect, test, type Page } from "@playwright/test";

/**
 * End-to-end tests against the running WindowsPulse stack (Next.js + FastAPI +
 * SQLite + live background monitor). Every test uses real HTTP calls; no API
 * response is mocked, except the explicit "backend disconnection" test, which
 * uses browser-level request interception to simulate a network outage.
 */

const SHOTS = "../screenshots/e2e";

async function shot(page: Page, name: string): Promise<void> {
  await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });
}

test.describe("dashboard loading", () => {
  test("overview loads live data without console errors", async ({ page }) => {
    const consoleErrors: string[] = [];
    page.on("console", (message) => {
      if (message.type() === "error") consoleErrors.push(message.text());
    });
    page.on("pageerror", (error) => consoleErrors.push(error.message));

    await page.goto("/");
    await expect(page.getByRole("heading", { name: "System overview" })).toBeVisible();
    await expect(page.getByText("CPU utilization", { exact: true })).toBeVisible();
    await expect(page.getByText("Monitoring service")).toBeVisible();
    await expect(page.getByText("Backend offline")).toHaveCount(0);
    await expect(page.locator("html")).toHaveClass(/dark/);
    await shot(page, "01-overview");
    expect(consoleErrors, consoleErrors.join("\n")).toEqual([]);
  });

  test("all ten sections render", async ({ page }) => {
    const routes: Array<[string, string]> = [
      ["/", "System overview"],
      ["/system", "System information"],
      ["/performance", "Performance monitor"],
      ["/processes", "Process analyzer"],
      ["/telemetry", "Telemetry history"],
      ["/anomalies", "Anomaly detection"],
      ["/reliability", "Reliability events"],
      ["/benchmarks", "Performance benchmarking"],
      ["/reports", "Diagnostic reports"],
      ["/settings", "Settings"],
    ];
    for (const [path, heading] of routes) {
      await page.goto(path);
      await expect(page.getByRole("heading", { name: heading })).toBeVisible();
      await expect(page.getByText("Backend offline")).toHaveCount(0);
    }
  });
});

test.describe("live metric updates", () => {
  test("performance monitor refreshes from the live collector", async ({ page }) => {
    await page.goto("/performance");
    await expect(page.getByRole("heading", { name: "Performance monitor" })).toBeVisible();
    await expect(page.getByText("CPU", { exact: true }).first()).toBeVisible();
    const updated = page.getByText(/^Updated \d/);
    await expect(updated).toBeVisible();
    const first = (await updated.textContent()) ?? "";
    await expect
      .poll(async () => (await updated.textContent()) ?? "", { timeout: 12_000 })
      .not.toBe(first);
    await expect(page.getByText("Backend offline")).toHaveCount(0);
    await shot(page, "02-performance");
  });
});

test.describe("process analyzer", () => {
  test("searching and sorting update the process table", async ({ page }) => {
    await page.goto("/processes");
    await expect(page.getByRole("heading", { name: "Process analyzer" })).toBeVisible();
    const firstRow = page.locator("tbody tr").first();
    await expect(firstRow).toBeVisible();
    const pid = ((await firstRow.locator("td").first().textContent()) ?? "").trim();
    expect(pid).toMatch(/^\d+$/);

    const sortRequest = page.waitForRequest(
      (request) => request.url().includes("/api/processes") && request.url().includes("sort_by=memory")
    );
    await page.getByRole("button", { name: /^Memory/ }).click();
    await sortRequest;
    await expect(page.locator("tbody tr").first()).toBeVisible();

    const searchRequest = page.waitForRequest(
      (request) =>
        request.url().includes("/api/processes") && request.url().includes(`search=${pid}`)
    );
    await page.getByLabel("Search processes").fill(pid);
    await searchRequest;
    await expect(page.locator("tbody tr")).toHaveCount(1);
    await expect(page.locator("tbody tr").first().locator("td").first()).toHaveText(pid);

    const detailRequest = page.waitForResponse(
      (response) => response.url().includes(`/api/processes/${pid}`) && response.status() === 200
    );
    await page.getByRole("button", { name: /View/ }).click();
    await detailRequest;
    await expect(page.getByText("Process details")).toBeVisible();
    await expect(page.getByText("Executable")).toBeVisible();
    await shot(page, "03-processes");
  });
});

test.describe("telemetry history", () => {
  test("range filter changes the query and the chart range", async ({ page }) => {
    await page.goto("/telemetry");
    await expect(page.getByRole("heading", { name: "Telemetry history" })).toBeVisible();
    const request = page.waitForRequest(
      (req) => req.url().includes("/api/telemetry/history") && req.url().includes("hours=1")
    );
    await page.getByRole("button", { name: "Last hour" }).click();
    await request;
    await expect(page.getByText("1h", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Last hour" })).toHaveClass(/bg-\[/);
    await expect(page.getByText("Samples in window")).toBeVisible();
    await page.getByRole("button", { name: "Last 6 hours" }).click();
    await expect(page.getByText("6h", { exact: true })).toBeVisible();
    await shot(page, "04-telemetry");
  });
});

test.describe("anomaly detection", () => {
  test("findings expand to show explanation and recommendation", async ({ page, request }) => {
    const settingsResponse = await request.get("/api/settings");
    expect(settingsResponse.ok()).toBeTruthy();
    const original = await settingsResponse.json();

    // Wait until the live monitor has stored at least two samples.
    await expect
      .poll(
        async () => {
          const stats = await (await request.get("/api/telemetry/stats?hours=1")).json();
          return stats.sample_count as number;
        },
        { timeout: 20_000 }
      )
      .toBeGreaterThanOrEqual(2);

    try {
      // Lower thresholds temporarily so the real rule engine produces a finding.
      const updated = await request.put("/api/settings", {
        data: {
          thresholds: {
            cpu_sustained_samples: 1,
            cpu_high_percent: 0,
            memory_high_percent: 0,
            low_memory_mb: 9000000,
            low_disk_percent: 100,
            anomaly_cooldown_minutes: 0,
          },
        },
      });
      expect(updated.ok()).toBeTruthy();
      const evaluated = await request.post("/api/anomalies/evaluate", { data: { force: true } });
      expect(evaluated.ok()).toBeTruthy();
      const evaluatedBody = await evaluated.json();
      expect(evaluatedBody.new_anomalies.length).toBeGreaterThan(0);

      await page.goto("/anomalies");
      await expect(page.getByRole("heading", { name: "Anomaly detection" })).toBeVisible();
      await expect(page.getByText("No AI or machine learning is used.")).toBeVisible();
      const summary = page.locator("details summary").first();
      await expect(summary).toBeVisible();
      await summary.click();
      await expect(page.getByText("Recommended diagnostic action").first()).toBeVisible();
      await expect(page.getByText(/Finding #\d+/).first()).toBeVisible();
      await shot(page, "05-anomalies");
    } finally {
      await request.put("/api/settings", {
        data: {
          sampling_interval_seconds: original.sampling_interval_seconds,
          retention_hours: original.retention_hours,
          thresholds: original.thresholds,
        },
      });
    }
  });
});

test.describe("reliability events", () => {
  test("filters change the request and availability is reported honestly", async ({
    page,
    request,
  }) => {
    const health = await (await request.get("/api/health")).json();
    await page.goto("/reliability");
    await expect(page.getByRole("heading", { name: "Reliability events" })).toBeVisible();

    if (health.platform.windows_features) {
      await expect(page.getByText("Event Log available.")).toBeVisible();
      const importResponse = page.waitForResponse(
        (response) => response.url().includes("/api/reliability/refresh")
      );
      await page.getByRole("button", { name: "Import events" }).click();
      await importResponse;
      await expect(
        page.getByText(/Imported|scanned|stored|Event Log/i).first()
      ).toBeVisible();
      const summary = page.locator("details summary").first();
      if ((await summary.count()) > 0) {
        await summary.click();
        await expect(page.getByText("Diagnostic note")).toBeVisible();
      }
    } else {
      await expect(page.getByText("Event Log unavailable.")).toBeVisible();
      await expect(page.getByRole("button", { name: "Import events" })).toBeDisabled();
    }

    const severityRequest = page.waitForRequest(
      (req) => req.url().includes("/api/reliability/events") && req.url().includes("severity=error")
    );
    await page.getByLabel("Filter by severity").selectOption("error");
    await severityRequest;

    const searchRequest = page.waitForRequest(
      (req) => req.url().includes("/api/reliability/events") && req.url().includes("search=Kernel")
    );
    await page.getByLabel("Search events").fill("Kernel");
    await searchRequest;

    const dateRequest = page.waitForRequest(
      (req) => req.url().includes("/api/reliability/events") && req.url().includes("start=")
    );
    await page.getByLabel("Start date").fill("2026-01-01");
    await dateRequest;
    await shot(page, "06-reliability");
  });
});

test.describe("benchmarking", () => {
  test("runs the selected benchmarks and stores the results", async ({ page }) => {
    await page.goto("/benchmarks");
    await expect(page.getByRole("heading", { name: "Performance benchmarking" })).toBeVisible();
    // Keep the run short: CPU only.
    await page.getByRole("button", { name: /Memory allocation/ }).click();
    await page.getByRole("button", { name: /File I\/O/ }).click();
    await page.getByLabel("Label (optional)").fill("e2e smoke");
    const runResponse = page.waitForResponse(
      (response) => response.url().includes("/api/benchmarks/run") && response.status() === 201,
      { timeout: 90_000 }
    );
    await page.getByRole("button", { name: "Run selected benchmarks" }).click();
    const response = await runResponse;
    const runs = await response.json();
    expect(runs.length).toBe(1);
    expect(runs[0].test_name).toBe("cpu");
    expect(runs[0].status).toBe("completed");
    await expect(page.getByText("benchmark run(s) completed")).toBeVisible();
    await expect(page.getByText("e2e smoke").first()).toBeVisible();
    await shot(page, "07-benchmarks");
  });
});

test.describe("diagnostic reports", () => {
  test("generates a PDF report and downloads it", async ({ page }) => {
    await page.goto("/reports");
    await expect(page.getByRole("heading", { name: "Diagnostic reports" })).toBeVisible();
    const generateResponse = page.waitForResponse(
      (response) => response.url().includes("/api/reports/generate") && response.status() === 201
    );
    await page.getByRole("button", { name: "Generate report" }).click();
    const response = await generateResponse;
    const report = await response.json();
    expect(report.format).toBe("pdf");
    expect(report.size_bytes).toBeGreaterThan(2000);
    await expect(page.getByText(`Report #${report.id} generated`)).toBeVisible();

    const downloadLink = page.locator(`a[href="/api/reports/${report.id}/download"]`);
    await expect(downloadLink).toBeVisible();
    const href = await downloadLink.getAttribute("href");
    const download = await page.request.get(href ?? "");
    expect(download.status()).toBe(200);
    expect(download.headers()["content-type"]).toContain("application/pdf");
    const body = await download.body();
    expect(body.subarray(0, 5).toString()).toBe("%PDF-");
    expect(body.length).toBe(report.size_bytes);
    await shot(page, "08-reports");
  });
});

test.describe("theme switching", () => {
  test("toggles light and dark and persists across reload", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "System overview" })).toBeVisible();
    await expect(page.locator("html")).toHaveClass(/dark/);
    await page.getByRole("button", { name: "Switch to light theme" }).click();
    await expect(page.locator("html")).not.toHaveClass(/dark/);
    expect(await page.evaluate(() => localStorage.getItem("wp-theme"))).toBe("light");
    await page.reload();
    await expect(page.locator("html")).not.toHaveClass(/dark/);
    await expect(page.getByRole("heading", { name: "System overview" })).toBeVisible();
    await shot(page, "09-overview-light");
    await page.getByRole("button", { name: "Switch to dark theme" }).click();
    await expect(page.locator("html")).toHaveClass(/dark/);
  });
});

test.describe("backend disconnection and recovery", () => {
  test("shows an offline state and recovers when the API returns", async ({ page }) => {
    await page.route("**/api/**", (route) => route.abort("failed"));
    await page.goto("/");
    await expect(page.getByText("Backend offline")).toBeVisible({ timeout: 15_000 });
    await expect(
      page.getByText("The dashboard cannot reach the monitoring API")
    ).toBeVisible();
    await shot(page, "10-offline");

    await page.unroute("**/api/**");
    await page.getByRole("button", { name: /Retry/ }).click();
    await expect(page.getByRole("heading", { name: "System overview" })).toBeVisible({
      timeout: 15_000,
    });
    await expect(page.getByText("Backend offline")).toHaveCount(0, { timeout: 15_000 });
    await expect(page.getByText("Connected").first()).toBeVisible({ timeout: 15_000 });
    await shot(page, "11-recovered");
  });
});
