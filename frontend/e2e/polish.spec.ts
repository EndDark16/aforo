import { PASSWORD, createStudio, registerClient } from "./api";
import { expect, test } from "./fixtures";
import { enterDemo, openClass, signIn } from "./helpers";

// Audits P1, P2, P7: titled pages, free spots, and focus back on the class after its dialog.
test("each page names itself and a closed class dialog gives focus back to its card", async ({
  page,
}) => {
  await enterDemo(page, "cliente");
  await expect(page).toHaveTitle(/^Reservar clase · Pulso Studio.* · Aforo$/);
  const card = openClass(page);
  await expect(card).toContainText(/\d+ libres?$/);
  await card.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(card).toBeFocused();

  await page.goto("/creditos");
  await expect(page).toHaveTitle(/^Mis créditos · Pulso Studio.* · Aforo$/);
});

// Audit P6: an empty list says what to do next.
test("empty lists suggest the next step", async ({ page, request }) => {
  const fx = await createStudio(request);
  const newcomer = await registerClient(request, fx, "Nueva Cliente");
  await signIn(page, fx.slug, newcomer.email, PASSWORD);
  await expect(page).toHaveURL(/\/reservar$/);
  await page.goto("/mis-reservas");
  await page.getByRole("link", { name: "Reservar una clase" }).first().click();
  await expect(page).toHaveURL(/\/reservar$/);
  await page.goto("/bandeja");
  await expect(page.getByText(/Aquí llegan las confirmaciones/)).toBeVisible();
});
