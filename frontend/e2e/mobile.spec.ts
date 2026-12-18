import { expect, test } from "@playwright/test";

import { enterDemo } from "./helpers";

test("clients navigate with the bottom bar on phones", async ({ page }) => {
  await enterDemo(page, "cliente");
  const bar = page.getByRole("navigation", { name: "Accesos rápidos" });
  await expect(bar).toBeVisible();
  await bar.getByRole("link", { name: "Bandeja" }).click();
  await expect(page).toHaveURL(/\/bandeja$/);
  await expect(page.getByRole("heading", { name: "Bandeja" })).toBeVisible();
});
