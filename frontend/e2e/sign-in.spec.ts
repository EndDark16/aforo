import { PASSWORD, createStudio, registerClient } from "./api";
import { expect, test } from "./fixtures";
import { enterDemo } from "./helpers";

test("the owner finds the studio by name, it is remembered, and a forgotten client password is reset", async ({
  page,
  request,
}) => {
  test.setTimeout(90_000);
  const fx = await createStudio(request);
  const client = await registerClient(request, fx, "Clara Olvido");
  const name = `Estudio ${fx.slug}`;

  // Nobody needs the slug: typing part of the name finds the studio.
  await page.goto("/ingresar");
  const search = page.getByRole("combobox", { name: "Estudio" });
  await expect(search).toHaveAttribute(
    "placeholder",
    "Busca tu estudio por nombre",
  );
  await search.fill(fx.slug.slice(0, 12));
  await page.getByRole("option", { name }).click();
  await expect(page.getByText(name, { exact: true })).toBeVisible();
  await page.getByLabel("Correo").fill(fx.owner.email);
  await page.getByLabel("Contraseña").fill(PASSWORD);
  await page.getByRole("button", { name: "Ingresar" }).click();
  await expect(page).toHaveURL(/\/estudio\/panel$/);

  // The owner gives the client a temporary password from the client's file.
  await page.goto(`/estudio/clientes/${client.id}`);
  await page.getByRole("button", { name: "Restablecer contraseña" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("dejará de funcionar");
  await dialog.getByRole("button", { name: "Sí, restablecer" }).click();
  const temporary = (await dialog.locator("code").textContent())?.trim() ?? "";
  expect(temporary.length).toBeGreaterThanOrEqual(10);
  await dialog.getByRole("button", { name: "Listo" }).click();

  // Back on the sign-in page, the studio from last time is already chosen.
  await page
    .getByRole("button", { name: "Salir" })
    .filter({ visible: true })
    .click();
  await expect(page).toHaveURL(/\/ingresar$/);
  await expect(page.getByText(name, { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Cambiar" })).toBeVisible();

  // The client signs in with the temporary password and is asked to replace it.
  await page.getByLabel("Correo").fill(client.email);
  await page.getByLabel("Contraseña").fill(temporary);
  await page.getByRole("button", { name: "Ingresar" }).click();
  await expect(page).toHaveURL(/\/cambiar-clave$/);
});

test("a studio page shows the studio's name, and an unknown link says so", async ({
  page,
  request,
  guard,
}) => {
  const fx = await createStudio(request);
  await page.goto(`/e/${fx.slug}`);
  await expect(
    page.getByRole("heading", { name: `Ingresar a Estudio ${fx.slug}` }),
  ).toBeVisible();
  await expect(page.getByText(`Estudio: ${fx.slug}`)).toHaveCount(0);

  guard.expectHttpError(404, /\/v1\/public\/studios\/no-existe$/);
  await page.goto("/e/no-existe");
  await expect(
    page.getByRole("heading", { name: "No encontramos este estudio" }),
  ).toBeVisible();
  await expect(page.getByLabel("Correo")).toHaveCount(0);
  await page.getByRole("link", { name: "Ir al inicio" }).click();
  await expect(page).toHaveURL(/\/$/);
});

test("the sign-in page explains what to do without an account or a password", async ({
  page,
}) => {
  await page.goto("/ingresar");
  await expect(
    page.getByText(
      "¿Eres cliente? Entra desde el enlace que te dio tu estudio.",
    ),
  ).toBeVisible();
  await expect(
    page.getByText(
      "¿Olvidaste tu contraseña? Pídele al estudio que la restablezca.",
    ),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Volver al inicio" }),
  ).toHaveAttribute("href", "/");
  await expect(
    page.getByRole("link", { name: "Probar la demo" }),
  ).toHaveAttribute("href", "/#demo");
});

for (const role of ["cliente", "coach", "dueña"] as const) {
  test(`leaving the demo as ${role} returns to the home page and its demo buttons`, async ({
    page,
  }) => {
    await enterDemo(page, role);
    await page
      .getByRole("button", { name: "Salir" })
      .filter({ visible: true })
      .click();
    await expect(page).toHaveURL(/\/$/);
    await expect(
      page.getByRole("button", { name: /Entrar como cliente/ }),
    ).toBeVisible();
    // Stays there: nothing sends the visitor on to the sign-in page afterwards.
    await page.waitForTimeout(500);
    await expect(page).toHaveURL(/\/$/);
  });
}
