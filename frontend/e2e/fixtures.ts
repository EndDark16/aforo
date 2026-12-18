import { expect, test as base, type Page } from "@playwright/test";

/**
 * Every test fails on a `console.error`, an uncaught page error or an HTTP 4xx/5xx answer to the
 * page, unless the test declares it with `expectHttpError` (for example a 404 it provokes on purpose).
 */
interface Guard {
  expectHttpError: (status: number, url: RegExp) => void;
}

export const test = base.extend<{ guard: Guard }>({
  guard: [
    async ({ page }, use) => {
      const problems: string[] = [];
      const allowed: { status: number; url: RegExp }[] = [];
      watch(page, problems, allowed);
      await use({
        expectHttpError: (status, url) => allowed.push({ status, url }),
      });
      expect(problems, "console errors or unexpected HTTP errors").toEqual([]);
    },
    { auto: true },
  ],
});

function watch(
  page: Page,
  problems: string[],
  allowed: { status: number; url: RegExp }[],
): void {
  const isAllowed = (status: number, url: string) =>
    allowed.some((a) => a.status === status && a.url.test(url));
  page.on("console", (message) => {
    if (message.type() !== "error") return;
    // The browser logs every failed request as a console error; those are judged by status below.
    if (message.text().startsWith("Failed to load resource")) return;
    problems.push(`console.error: ${message.text()}`);
  });
  page.on("pageerror", (error) =>
    problems.push(`page error: ${error.message}`),
  );
  page.on("response", (response) => {
    const status = response.status();
    if (status < 400) return;
    if (isAllowed(status, response.url())) return;
    problems.push(
      `HTTP ${status} ${response.request().method()} ${response.url()}`,
    );
  });
}

export { expect };
