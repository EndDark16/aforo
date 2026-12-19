import AxeBuilder from "@axe-core/playwright";

import {
  PASSWORD,
  book,
  call,
  createStudio,
  registerClient,
  sell,
} from "./api";
import { expect, test } from "./fixtures";
import { signIn } from "./helpers";
import {
  ROLE_ROUTES,
  VIEWPORTS,
  demoSession,
  resolveRoute,
  settle,
  type Role,
} from "./routes";

async function seriousViolations(
  page: import("@playwright/test").Page,
): Promise<string[]> {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  return results.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map(
      (v) =>
        `[${v.impact}] ${v.id} — ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`,
    );
}

// States the demo shows only at some hours: a booking past its cancellation deadline renders the
// red "lose the credit" button. A 72-hour cutoff makes it late whatever time the suite runs.
test("a late cancellation button keeps AA contrast and fits on a phone", async ({
  page,
  request,
}) => {
  const fx = await createStudio(request);
  await call(request, "PATCH", "/v1/studio", {
    token: fx.owner.token,
    data: { policies: { cancel_cutoff_hours: 72 } },
  });
  const client = await registerClient(request, fx, "Tarde Cliente");
  await sell(request, fx, client);
  await book(request, client, fx.sessionId);
  await signIn(page, fx.slug, client.email, PASSWORD);
  await expect(page).toHaveURL(/\/reservar$/);
  await page.goto("/mis-reservas");
  const late = page.locator('[data-variant="destructive"]').first();
  await expect(late).toBeVisible();
  expect(await seriousViolations(page)).toEqual([]);
  // On a phone the long red button wraps under the class instead of squeezing its date.
  await page.setViewportSize({ width: 375, height: 812 });
  const when = page
    .getByText(fx.className)
    .locator("xpath=following-sibling::p[1]");
  const box = await when.boundingBox();
  expect(box?.height ?? 0).toBeLessThan(30);
});

// Quality gate: no serious or critical axe violation on any screen of any role, phone or laptop.
for (const viewport of VIEWPORTS) {
  test.describe(`axe at ${viewport.width} px`, () => {
    test.use({ viewport });

    for (const role of Object.keys(ROLE_ROUTES) as Role[]) {
      test(`${role}: no serious or critical violations`, async ({
        page,
        guard,
      }) => {
        test.setTimeout(120_000);
        guard.expectHttpError(404, /\/studios\/no-existe/);
        const token = await demoSession(page, role);
        const found: string[] = [];
        for (const route of ROLE_ROUTES[role].routes) {
          const target = await resolveRoute(page, token, route);
          await page.goto(target);
          await settle(page);
          const results = await new AxeBuilder({ page })
            .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
            .analyze();
          for (const v of results.violations) {
            if (v.impact !== "serious" && v.impact !== "critical") continue;
            const where = v.nodes
              .slice(0, 3)
              .map((n) => n.target.join(" "))
              .join(" | ");
            found.push(`${route}: [${v.impact}] ${v.id} — ${where}`);
          }
        }
        expect(found).toEqual([]);
      });
    }
  });
}
