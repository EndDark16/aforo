import AxeBuilder from "@axe-core/playwright";

import { expect, test } from "./fixtures";
import {
  ROLE_ROUTES,
  VIEWPORTS,
  demoSession,
  resolveRoute,
  settle,
  type Role,
} from "./routes";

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
