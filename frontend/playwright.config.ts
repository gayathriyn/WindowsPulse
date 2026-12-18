import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests. Requires both servers:
 *   backend:  uvicorn app.main:app --host 127.0.0.1 --port 8000
 *   frontend: npm run dev (or npm run start after a build)
 * Then: npx playwright install chromium && npm run e2e
 *
 * Reports are written to ../docs/test-reports/ (HTML + JSON) so they are kept
 * with the project documentation. Screenshots: screenshots/e2e/*.png.
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  expect: { timeout: 15_000 },
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  reporter: [
    ["list"],
    ["html", { outputFolder: "../docs/test-reports/playwright-report", open: "never" }],
    ["json", { outputFile: "../docs/test-reports/playwright-results.json" }],
  ],
  outputDir: "test-results/artifacts",
  use: {
    baseURL: process.env.E2E_BASE_URL || "http://127.0.0.1:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "off",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 1000 } } }],
});
