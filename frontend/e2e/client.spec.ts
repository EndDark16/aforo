import { expect, test } from "@playwright/test";

import { enterDemo, openClass, uniqueEmail } from "./helpers";

test("a client books a class, sees it in their bookings and cancels it with a refund", async ({
  page,
}) => {
  await enterDemo(page, "cliente");
  const credits = page.getByText(/Tienes \d+ créditos? disponibles?/);
  await expect(credits).toBeVisible();
  const before = Number((await credits.textContent())?.match(/\d+/)?.[0]);

  // Next week always has bookable classes in the seeded demo.
  await page.getByRole("button", { name: "Semana siguiente" }).click();
  const card = openClass(page);
  const className =
    (await card.locator("span.font-medium").first().textContent()) ?? "";
  await card.click();
  await page.getByRole("button", { name: "Reservar (1 crédito)" }).click();
  await expect(page.getByText(/¡Reserva confirmada!/)).toBeVisible();
  await expect(page.getByText(`Tienes ${before - 1} crédito`)).toBeVisible();

  await page.getByRole("link", { name: "Mis reservas" }).first().click();
  const row = page
    .getByTestId("booking-row")
    .filter({ hasText: className })
    .first();
  await expect(row).toBeVisible();
  await row.getByRole("button", { name: "Cancelar" }).click();
  await page.getByRole("button", { name: "Sí, cancelar" }).click();
  await expect(
    page.getByText("Reserva cancelada. Te devolvimos el crédito."),
  ).toBeVisible();

  await page.getByRole("link", { name: "Créditos" }).first().click();
  await expect(page.getByTestId("credits-available")).toHaveText(
    String(before),
  );
  await expect(
    page.getByRole("cell", { name: "Devolución" }).first(),
  ).toBeVisible();
});

test("a new client registers with privacy consent and lands on the calendar", async ({
  page,
}) => {
  await page.goto("/e/pulso-demo/registro");
  await page.getByLabel("Nombre completo").fill("Cliente de Prueba");
  await page.getByLabel("Correo").fill(uniqueEmail("e2e.client"));
  await page.getByLabel("Contraseña").fill("una-clave-segura-1");
  await page.getByRole("button", { name: "Crear cuenta" }).click();
  await expect(
    page.getByText("Debes aceptar la política de tratamiento de datos"),
  ).toBeVisible();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Crear cuenta" }).click();
  await expect(page).toHaveURL(/\/reservar$/);
  await expect(page.getByText("Tienes 0 créditos disponibles.")).toBeVisible();
});

test("protected pages send anonymous visitors to sign in", async ({ page }) => {
  await page.goto("/estudio/panel");
  await expect(page).toHaveURL(/\/ingresar$/);
});
