import { expect, test } from "./fixtures";

import {
  PASSWORD,
  book,
  createCoach,
  createStudio,
  demoSessionId,
  getStatus,
  joinWaitlist,
  registerClient,
  sell,
} from "./api";
import { signIn, signOut } from "./helpers";

test("A cancels, B gets the offer in the inbox, accepts it and the coach marks attendance", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  const fx = await createStudio(request);
  const ana = await registerClient(request, fx, "Ana Prueba");
  const beto = await registerClient(request, fx, "Beto Prueba");
  await sell(request, fx, ana);
  await sell(request, fx, beto);
  await book(request, ana, fx.sessionId);
  await joinWaitlist(request, beto, fx.sessionId);

  // A cancels from "Mis reservas" and gets the credit back.
  await signIn(page, fx.slug, ana.email, PASSWORD);
  await expect(page).toHaveURL(/\/reservar$/);
  await page.getByRole("link", { name: "Mis reservas" }).first().click();
  await page
    .getByTestId("booking-row")
    .filter({ hasText: fx.className })
    .getByRole("button", { name: "Cancelar" })
    .click();
  await page.getByRole("button", { name: "Sí, cancelar" }).click();
  await expect(
    page.getByText("Reserva cancelada. Te devolvimos el crédito."),
  ).toBeVisible();
  await signOut(page);

  // B finds the offer email in the inbox (sent by the outbox dispatcher) and accepts the seat.
  await signIn(page, fx.slug, beto.email, PASSWORD);
  await expect(page).toHaveURL(/\/reservar$/);
  await page.getByRole("link", { name: "Bandeja" }).first().click();
  await expect(page).toHaveURL(/\/bandeja$/);
  await expect(async () => {
    await page.reload();
    await expect(
      page.getByText(`¡Se liberó un cupo en ${fx.className}!`),
    ).toBeVisible({
      timeout: 2_000,
    });
  }).toPass({ timeout: 40_000 });
  await page.getByRole("link", { name: "Mis reservas" }).first().click();
  await page.getByRole("tab", { name: /En espera/ }).click();
  await page.getByRole("button", { name: "Aceptar cupo" }).click();
  await expect(
    page.getByText("¡Cupo aceptado! Tu reserva está confirmada."),
  ).toBeVisible();
  await page.getByRole("tab", { name: /Próximas/ }).click();
  await expect(
    page.getByTestId("booking-row").filter({ hasText: fx.className }),
  ).toBeVisible();
  await signOut(page);

  // A new coach changes the temporary password, opens today's class and marks B as attended.
  const coach = await createCoach(request, fx);
  await signIn(page, fx.slug, coach.email, coach.temporary);
  await expect(page).toHaveURL(/\/cambiar-clave$/);
  await page.getByLabel("Contraseña actual").fill(coach.temporary);
  await page.getByLabel("Nueva contraseña", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Repite la nueva contraseña").fill(PASSWORD);
  await page.getByRole("button", { name: "Guardar contraseña" }).click();
  await expect(page).toHaveURL(/\/estudio$/);
  await page
    .getByRole("link", { name: new RegExp(fx.className) })
    .first()
    .click();
  const row = page.getByTestId("roster-row").filter({ hasText: "Beto Prueba" });
  await row.getByRole("button", { name: "Asistió", exact: true }).click();
  await page.getByRole("button", { name: /Guardar/ }).click();
  await expect(page.getByText("Asistencia guardada.")).toBeVisible();
});

test("the owner sells a package and the client's balance goes up", async ({
  page,
  request,
}) => {
  const fx = await createStudio(request);
  const carla = await registerClient(request, fx, "Carla Prueba");
  await signIn(page, fx.slug, fx.owner.email, PASSWORD);
  await expect(page).toHaveURL(/\/estudio\/panel$/);
  await page.getByRole("link", { name: "Clientes" }).first().click();
  await page.getByRole("link", { name: "Carla Prueba" }).click();
  const balance = page.getByTestId("client-credits");
  await expect(balance).toHaveText("0");
  await page.getByRole("button", { name: "Vender paquete" }).click();
  await page.getByRole("combobox", { name: "Paquete" }).click();
  await page.getByRole("option", { name: /^4 clases/ }).click();
  await page.getByRole("button", { name: "Revisar venta" }).click();
  await expect(page.getByRole("dialog")).toContainText("Total");
  await page.getByRole("button", { name: "Confirmar venta" }).click();
  await expect(page.getByText(/Venta registrada: 4 créditos/)).toBeVisible();
  await expect(balance).toHaveText("4");
  await signOut(page);

  await signIn(page, fx.slug, carla.email, PASSWORD);
  await expect(page.getByText("Tienes 4 créditos disponibles.")).toBeVisible();
});

test("a client of another studio never sees Pulso's schedule", async ({
  page,
  request,
  guard,
}) => {
  // Opening Pulso's class on purpose: the API must answer 403/404.
  guard.expectHttpError(403, /\/v1\/sessions\/[^/]+\/roster$/);
  guard.expectHttpError(404, /\/v1\/sessions\/[^/]+$/);
  const fx = await createStudio(request);
  const dani = await registerClient(request, fx, "Dani Prueba");
  const pulsoSession = await demoSessionId(request);
  expect(
    await getStatus(request, `/v1/sessions/${pulsoSession}`, dani.token),
  ).toBe(404);

  await signIn(page, fx.slug, dani.email, PASSWORD);
  await expect(page).toHaveURL(/\/reservar$/);
  const cards = page.getByTestId("session-card");
  await expect(cards).toHaveCount(1);
  await expect(cards.first()).toContainText(fx.className);
  await page.goto(`/estudio/clases/${pulsoSession}`);
  await expect(page).toHaveURL(/\/reservar$/);
});
