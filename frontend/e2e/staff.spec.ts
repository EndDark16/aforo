import { expect, test } from "@playwright/test";

import { enterDemo, uniqueEmail } from "./helpers";

test("the owner sees the dashboard and sells a package", async ({ page }) => {
  await enterDemo(page, "dueña");
  await expect(page.getByText("Ingresos del mes")).toBeVisible();
  await expect(
    page.getByRole("table", { name: "Ocupación promedio por día y hora" }),
  ).toBeVisible();

  await page.getByRole("link", { name: "Clientes" }).first().click();
  await page.getByRole("link", { name: "Valentina Ríos" }).click();
  await page.getByRole("button", { name: "Vender paquete" }).click();
  await page.getByRole("combobox", { name: "Paquete" }).click();
  await page.getByRole("option", { name: /^4 clases/ }).click();
  await page.getByRole("button", { name: "Revisar venta" }).click();
  await page.getByRole("button", { name: "Confirmar venta" }).click();
  await expect(page.getByText(/Venta registrada: 4 créditos/)).toBeVisible();

  await page.getByRole("link", { name: "Ventas" }).first().click();
  await expect(
    page.getByRole("row").filter({ hasText: "Valentina Ríos" }).first(),
  ).toBeVisible();
  await page.getByRole("link", { name: "Auditoría" }).first().click();
  // Each entry reads as a sentence; the raw data waits behind "Ver datos técnicos" (I15).
  await expect(
    page
      .getByText(/vendió el paquete 4 clases a Valentina Ríos por \$ 80\.000/)
      .first(),
  ).toBeVisible();
  await page.getByRole("combobox", { name: "Tipo de acción" }).click();
  await page.getByRole("option", { name: "Ventas" }).click();
  await expect(page.getByText(/vendió el paquete/).first()).toBeVisible();
  await expect(page.getByText(/se unió a la lista de espera/)).toHaveCount(0);
});

test("a coach opens today's class roster but cannot reach owner pages", async ({
  page,
}) => {
  await enterDemo(page, "coach");
  await page.getByTestId("upcoming-class").first().click();
  await expect(page).toHaveURL(/\/estudio\/clases\//);
  await expect(
    page.getByText("Lista de espera", { exact: true }),
  ).toBeVisible();
  await page.goto("/estudio/panel");
  await expect(page).toHaveURL(/\/estudio$/);
});

test("a new owner registers a studio and lands on its settings", async ({
  page,
}) => {
  const suffix = `${Date.now()}`.slice(-8);
  await page.goto("/registro");
  await page.getByLabel("Nombre del estudio").fill(`Estudio Prueba ${suffix}`);
  await expect(page.getByLabel("Identificador del enlace")).toHaveValue(
    `estudio-prueba-${suffix}`,
  );
  await page.getByLabel("Tu nombre").fill("Dueña de Prueba");
  await page.getByLabel("Correo").fill(uniqueEmail("e2e.owner"));
  await page.getByLabel("Contraseña").fill("una-clave-segura-1");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Crear estudio" }).click();
  await expect(page).toHaveURL(/\/estudio\/ajustes$/);
  await expect(page.getByLabel("Enlace para tus clientes")).toHaveValue(
    new RegExp(`/e/estudio-prueba-${suffix}$`),
  );
});
