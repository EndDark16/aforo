import { PASSWORD, createStudio, registerClient } from "./api";
import { expect, test } from "./fixtures";
import { signIn } from "./helpers";

// Audit I7: the front desk finds the client by any detail, or signs them up, and confirms a summary.
test("a sale finds the client by phone and shows a summary before confirming", async ({
  page,
  request,
}) => {
  const fx = await createStudio(request);
  await registerClient(request, fx, "Paula Celular", "3105550101");
  await signIn(page, fx.slug, fx.owner.email, PASSWORD);
  await expect(page).toHaveURL(/\/estudio\/panel$/);
  await page.goto("/estudio/ventas");

  await page.getByRole("button", { name: "Nueva venta" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Cliente").fill("310555");
  await dialog.getByRole("button", { name: /Paula Celular/ }).click();
  await dialog.getByRole("combobox", { name: "Paquete" }).click();
  await page.getByRole("option", { name: /^4 clases/ }).click();
  await dialog.getByRole("button", { name: "Revisar venta" }).click();

  await expect(dialog.getByRole("heading")).toHaveText("Confirma la venta");
  for (const label of [
    "Paula Celular",
    "4 clases",
    "Vence",
    "Efectivo",
    "Total",
  ])
    await expect(dialog).toContainText(label);
  await dialog.getByRole("button", { name: "Confirmar venta" }).click();
  await expect(
    page.getByText(/Venta registrada: 4 créditos para Paula Celular/),
  ).toBeVisible();
});

test("a new client is signed up inside the sale, with the staff confirming consent", async ({
  page,
  request,
}) => {
  const fx = await createStudio(request);
  await signIn(page, fx.slug, fx.owner.email, PASSWORD);
  await expect(page).toHaveURL(/\/estudio\/panel$/);
  await page.goto("/estudio/ventas");

  await page.getByRole("button", { name: "Nueva venta" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("button", { name: "Cerrar" })).toBeVisible();
  await dialog.getByLabel("Cliente").fill("Nora Nueva");
  await dialog.getByRole("button", { name: "Cliente nuevo" }).click();
  await expect(dialog.getByLabel("Nombre completo")).toHaveValue("Nora Nueva");
  await dialog.getByLabel("Correo").fill(`nora.${Date.now()}@example.com`);
  await dialog.getByLabel("Celular (opcional)").fill("3105550202");
  await dialog.getByRole("button", { name: "Crear cliente" }).click();
  await expect(dialog.getByRole("alert")).toContainText("autorizó");
  await dialog.getByLabel(/El cliente autorizó/).check();
  await dialog.getByRole("button", { name: "Crear cliente" }).click();
  await expect(dialog).toContainText("Contraseña temporal");
  await expect(dialog).toContainText("Nora Nueva");

  await dialog.getByRole("combobox", { name: "Paquete" }).click();
  await page.getByRole("option", { name: /^4 clases/ }).click();
  await dialog.getByRole("button", { name: "Revisar venta" }).click();
  await dialog.getByRole("button", { name: "Confirmar venta" }).click();
  await expect(
    page.getByText(/Venta registrada: 4 créditos para Nora Nueva/),
  ).toBeVisible();
});
