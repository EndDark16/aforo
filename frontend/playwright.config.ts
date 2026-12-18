import { defineConfig, devices } from "@playwright/test";

const PORT = Number(process.env.WEB_PORT ?? 3000);
const baseURL = process.env.E2E_BASE_URL ?? `http://localhost:${PORT}`;
const local = /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?/.test(baseURL);
/**
 * Against a deployed site only the e2e-smoke suite runs: it works in its own throwaway studio and
 * never signs in to the public demo. `E2E_SMOKE=1` runs that same suite locally.
 */
const smokeOnly = !local || process.env.E2E_SMOKE === "1";

const SMOKE = /smoke[\\/]/;
const smokeProjects = [
  {
    name: "smoke-setup",
    testMatch: /smoke[\\/]setup\.ts/,
    teardown: "smoke-teardown",
  },
  { name: "smoke-teardown", testMatch: /smoke[\\/]teardown\.ts/ },
  {
    name: "smoke-desktop",
    use: { ...devices["Desktop Chrome"] },
    testMatch: /smoke[\\/]walk\.spec\.ts/,
    dependencies: ["smoke-setup"],
  },
  {
    name: "smoke-mobile",
    use: { ...devices["Pixel 7"] },
    testMatch: /smoke[\\/]walk\.spec\.ts/,
    dependencies: ["smoke-desktop"],
  },
];
const demoProjects = [
  {
    name: "desktop",
    use: { ...devices["Desktop Chrome"] },
    testIgnore: [/mobile\.spec\.ts/, SMOKE],
  },
  {
    name: "mobile",
    use: { ...devices["Pixel 7"] },
    testMatch: /mobile\.spec\.ts/,
  },
];

/**
 * End-to-end tests run against a real API (started separately, see .github/workflows/e2e.yml)
 * seeded with the demo studio. Locally: start the API on :8000, seed the demo, then `npm run e2e`.
 */
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  timeout: 45_000,
  expect: { timeout: 10_000 },
  use: {
    baseURL,
    locale: "es-CO",
    timezoneId: "America/Bogota",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: smokeOnly ? smokeProjects : demoProjects,
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : {
        command: `npm run start -- --port ${PORT}`,
        url: baseURL,
        reuseExistingServer: !process.env.CI,
        timeout: 120_000,
      },
});
