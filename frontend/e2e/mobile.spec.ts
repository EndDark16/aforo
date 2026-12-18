import { expect, test } from "@playwright/test";

import { PASSWORD, createStudio, registerClient, sell } from "./api";
import { enterDemo, signIn } from "./helpers";

test("clients navigate with the bottom bar on phones", async ({ page }) => {
  await enterDemo(page, "cliente");
  const bar = page.getByRole("navigation", { name: "Accesos rápidos" });
  await expect(bar).toBeVisible();
  await bar.getByRole("link", { name: "Bandeja" }).click();
  await expect(page).toHaveURL(/\/bandeja$/);
  await expect(page.getByRole("heading", { name: "Bandeja" })).toBeVisible();
});

// Audit C1: on phones a strip of days opens on today and lists only that day's classes.
test("the phone calendar opens on today in the day strip", async ({
  page,
  request,
}) => {
  const fx = await createStudio(request);
  const client = await registerClient(request, fx, "Carla Celular");
  await sell(request, fx, client);
  await signIn(page, fx.slug, client.email, PASSWORD);
  const strip = page.getByRole("group", { name: "Días de la semana" });
  await expect(
    strip.getByRole("button", { pressed: true }),
  ).toHaveAccessibleName(/, hoy$/);
  const first = page.getByTestId("session-card").first();
  await expect(first).toContainText(fx.className);
  await expect(first).toBeInViewport();
  // Another day shows only that day's classes.
  await strip.getByRole("button", { pressed: false }).last().click();
  await expect(page.getByTestId("session-card")).toHaveCount(0);
});
