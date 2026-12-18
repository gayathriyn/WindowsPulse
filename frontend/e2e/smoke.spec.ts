import { expect, test } from "@playwright/test";

test("overview renders live system data", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "System overview" })).toBeVisible();
  await expect(page.getByText("CPU utilization", { exact: true })).toBeVisible();
  await expect(page.getByText("Monitoring service")).toBeVisible();
  await expect(page.getByText("Backend offline")).toHaveCount(0);
});

test("navigation reaches the main modules", async ({ page }) => {
  await page.goto("/");
  for (const [label, heading] of [
    ["System Information", "System information"],
    ["Process Analyzer", "Process analyzer"],
    ["Anomaly Detection", "Anomaly detection"],
    ["Reliability Events", "Reliability events"],
    ["Benchmarking", "Performance benchmarking"],
  ] as const) {
    await page.getByRole("link", { name: label }).click();
    await expect(page.getByRole("heading", { name: heading })).toBeVisible();
  }
});

test("theme toggle changes the document class", async ({ page }) => {
  await page.goto("/");
  const before = await page.locator("html").getAttribute("class");
  await page.getByRole("button", { name: /switch to|toggle theme/i }).last().click();
  const after = await page.locator("html").getAttribute("class");
  expect(before).not.toBe(after);
});
