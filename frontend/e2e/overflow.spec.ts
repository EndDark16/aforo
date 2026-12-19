import { expect, test } from "./fixtures";
import {
  ROLE_ROUTES,
  VIEWPORTS,
  demoSession,
  resolveRoute,
  settle,
  type Role,
} from "./routes";

// Audit C5: no screen of any role scrolls sideways, on a phone or on a laptop.
for (const viewport of VIEWPORTS) {
  test.describe(`at ${viewport.width} px`, () => {
    test.use({ viewport });

    for (const role of Object.keys(ROLE_ROUTES) as Role[]) {
      test(`${role}: no page is wider than the screen`, async ({
        page,
        guard,
      }) => {
        // The unknown studio page asks for a studio that does not exist, on purpose.
        guard.expectHttpError(404, /\/studios\/no-existe/);
        const token = await demoSession(page, role);
        const wide: string[] = [];
        for (const route of ROLE_ROUTES[role].routes) {
          const target = await resolveRoute(page, token, route);
          await page.goto(target);
          await settle(page);
          // The page itself, and any inner area that would make people scroll sideways (a table
          // inside an overflow-x container is cut just the same).
          const found = await page.evaluate(() => {
            const out: string[] = [];
            const doc = document.documentElement;
            if (doc.scrollWidth > window.innerWidth)
              out.push(`page ${doc.scrollWidth} px > ${window.innerWidth} px`);
            for (const el of document.querySelectorAll<HTMLElement>("body *")) {
              const style = getComputedStyle(el);
              if (!["auto", "scroll"].includes(style.overflowX)) continue;
              if (el.clientWidth === 0 || el.scrollWidth <= el.clientWidth + 1)
                continue;
              const name =
                el.getAttribute("aria-label") ??
                el.querySelector("th, h2, h3")?.textContent ??
                el.className.toString().slice(0, 40);
              out.push(
                `"${name}" ${el.scrollWidth} px in ${el.clientWidth} px`,
              );
            }
            return out;
          });
          for (const problem of found) wide.push(`${target}: ${problem}`);
        }
        expect(wide, "pages with horizontal scroll").toEqual([]);
      });
    }
  });
}
