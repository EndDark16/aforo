import { PASSWORD, createStudio } from "./api";
import { expect, test } from "./fixtures";
import { signIn } from "./helpers";

// Audits I13, I14: the dashboard links its figures and the schedule says what it will publish.
test("the owner goes from the dashboard to today's classes and publishes the counted weeks", async ({
  page,
  request,
}) => {
  const fx = await createStudio(request);
  await signIn(page, fx.slug, fx.owner.email, PASSWORD);
  await expect(page).toHaveURL(/\/estudio\/panel$/);
  await expect(page.getByText("Ocupación del mes")).toBeVisible();
  await page.getByRole("link", { name: "Clases hoy" }).click();
  await expect(page).toHaveURL(/\/estudio$/);

  // The old address still works.
  await page.goto("/estudio/catalogo");
  await expect(page).toHaveURL(/\/estudio\/horario$/);
  await expect(page.getByText("Sin clases")).toHaveCount(6);
  const row = page.getByTestId("template-row");
  await expect(row).toContainText(fx.className);
  await expect(row).toContainText(/\d{1,2}:\d{2} (a|p)\. m\./);
  await expect(row).toContainText("1 cupo");

  // Four weeks from today; this week's class already exists.
  const publish = page.getByRole("button", { name: "Generar 3 clases" });
  await expect(publish).toBeVisible();
  await publish.click();
  await expect(page.getByText(/Se crearon 3 clases/)).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Todo está publicado" }),
  ).toBeDisabled();
});

// Audits I16, I17: settings that know they changed, and packages with a single on-sale control.
test("settings warn about unsaved changes and packages say when they are off sale", async ({
  page,
  request,
}) => {
  const fx = await createStudio(request);
  await signIn(page, fx.slug, fx.owner.email, PASSWORD);
  await expect(page).toHaveURL(/\/estudio\/panel$/);
  await page.goto("/estudio/ajustes");

  const bar = page.getByRole("region", { name: "Cambios sin guardar" });
  await expect(bar).toHaveCount(0);
  const limit = page.getByLabel("Inasistencias para bloquear");
  await expect(limit).toBeEnabled();
  await page
    .getByRole("switch", { name: /Bloquear automáticamente/ })
    .or(page.getByLabel("Bloquear automáticamente por inasistencias"))
    .first()
    .click();
  await expect(limit).toBeDisabled();
  await expect(bar).toBeVisible();
  await bar.getByRole("button", { name: "Descartar" }).click();
  await expect(bar).toHaveCount(0);
  await expect(limit).toBeEnabled();

  await page.getByLabel("Tiempo para aceptar un cupo").fill("45");
  // Leaving through a link asks first; staying keeps the change.
  page.once("dialog", (dialog) => void dialog.dismiss());
  await page
    .getByRole("navigation", { name: "Principal" })
    .getByRole("link", { name: "Paquetes" })
    .click();
  await expect(page).toHaveURL(/\/estudio\/ajustes$/);
  await bar.getByRole("button", { name: "Guardar" }).click();
  await expect(page.getByText("Ajustes guardados.")).toBeVisible();
  await expect(bar).toHaveCount(0);
  await expect(page.getByLabel("Tiempo para aceptar un cupo")).toHaveValue(
    "45",
  );

  await page
    .getByRole("navigation", { name: "Principal" })
    .getByRole("link", { name: "Paquetes" })
    .click();
  const card = page.getByTestId("package-card").first();
  await expect(card).not.toContainText("Activo");
  await expect(card).not.toContainText("No disponible a la venta");
  await card.getByRole("switch").click();
  await expect(card).toContainText("No disponible a la venta");
});
