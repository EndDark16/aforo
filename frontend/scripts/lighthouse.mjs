// Lighthouse (mobile) on the home page, the client's booking page and the owner's dashboard.
// Usage: node scripts/lighthouse.mjs <production web base URL> <output dir>
// Signs in through the one-click demo inside the same Chrome that Lighthouse drives, and keeps its
// cookies between runs, so the signed-in pages are audited as people see them.
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";

import { chromium } from "@playwright/test";
import lighthouse from "lighthouse";

const [baseURL = "http://localhost:3100", outDir = "../docs/ux/lighthouse"] =
  process.argv.slice(2);
const PORT = 9333;

const PAGES = [
  { name: "inicio", role: null, path: "/" },
  { name: "reservar", role: "Valentina · cliente", path: "/reservar" },
  { name: "panel", role: "Laura · dueña", path: "/estudio/panel" },
];

const THRESHOLDS = { accessibility: 95, "best-practices": 95, performance: 85 };

await mkdir(outDir, { recursive: true });
// A persistent context is the browser's default one, the same Lighthouse opens its tab in, so
// the demo sign-in cookie reaches the audited page.
const profile = await mkdtemp(path.join(tmpdir(), "aforo-lh-"));
const context = await chromium.launchPersistentContext(profile, {
  args: [`--remote-debugging-port=${PORT}`],
});
const page = context.pages()[0] ?? (await context.newPage());
const summary = [];
let failed = false;

for (const target of PAGES) {
  if (target.role) {
    // Sign out of any previous role, then in as this one.
    await context.clearCookies();
    await page.goto(`${baseURL}/`);
    await page
      .getByRole("button", { name: `Entrar como ${target.role}` })
      .click();
    await page.waitForURL(`**${target.path}`);
  }
  const result = await lighthouse(
    `${baseURL}${target.path}`,
    {
      port: PORT,
      output: "html",
      logLevel: "error",
      disableStorageReset: true,
    },
    {
      extends: "lighthouse:default",
      settings: {
        onlyCategories: ["performance", "accessibility", "best-practices"],
        formFactor: "mobile",
        disableStorageReset: true,
      },
    },
  );
  const scores = Object.fromEntries(
    Object.entries(result.lhr.categories).map(([id, c]) => [
      id,
      Math.round((c.score ?? 0) * 100),
    ]),
  );
  const landed = new URL(result.lhr.finalDisplayedUrl).pathname;
  if (landed !== target.path) {
    console.error(
      `${target.name}: audited ${landed} instead of ${target.path}`,
    );
    failed = true;
  }
  await writeFile(path.join(outDir, `${target.name}.html`), result.report);
  for (const [id, min] of Object.entries(THRESHOLDS))
    if ((scores[id] ?? 0) < min) failed = true;
  summary.push({ page: target.name, ...scores });
  console.log(target.name, scores);
}

await writeFile(
  path.join(outDir, "summary.json"),
  `${JSON.stringify({ thresholds: THRESHOLDS, results: summary }, null, 2)}\n`,
);
await context.close();
await rm(profile, { recursive: true, force: true });
if (failed) {
  console.error("Below the thresholds:", THRESHOLDS);
  process.exitCode = 1;
}
