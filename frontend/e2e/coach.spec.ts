import { expect, test } from "./fixtures";
import { enterDemo } from "./helpers";

/** "6:00 p. m." → minutes after midnight. */
function minutes(label: string): number {
  const [, h, m, half] = /(\d+):(\d+)\s*([ap])/.exec(label) ?? [];
  return ((Number(h) % 12) + (half === "p" ? 12 : 0)) * 60 + Number(m);
}

test("the coach sees today and tomorrow in time order, with their own and finished classes marked", async ({
  page,
}) => {
  await enterDemo(page, "coach");
  await expect(page.getByRole("tab", { name: "Hoy y mañana" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  const today = page
    .getByRole("region", { name: "Hoy" })
    .getByTestId("upcoming-class");
  await expect(today.first()).toBeVisible();
  const order = (
    await today.evaluateAll((links) =>
      links.map((l) => l.querySelector("span")?.textContent ?? ""),
    )
  ).map(minutes);
  expect(order.length).toBeGreaterThan(0);
  expect(order).toEqual([...order].sort((a, b) => a - b));

  // The demo coach teaches some of today's classes; those carry "Tu clase".
  await expect(page.getByText("Tu clase").first()).toBeVisible();
  // A class already over says so instead of showing a seat count.
  for (const finished of await today.and(page.locator("[data-over]")).all())
    await expect(finished).toContainText(/Terminada|Cancelada/);

  // The week is one tap away, not repeated under today's list.
  await expect(page.getByText("Esta semana")).toHaveCount(0);
  await page.getByRole("tab", { name: "Semana" }).click();
  await expect(page.getByText("Esta semana")).toBeVisible();
});
