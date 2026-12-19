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

// Audit I5: every role gets a bottom bar on phones; the menu holds the rest and the account.
const PHONE_NAV = {
  cliente: {
    bar: ["Reservar", "Mis reservas", "Créditos", "Bandeja"],
    menu: [],
    role: "Cliente",
  },
  coach: {
    bar: ["Clases", "Clientes", "Ventas", "Bandeja"],
    menu: [],
    role: "Coach",
  },
  dueña: {
    bar: ["Panel", "Clases", "Clientes", "Ventas"],
    menu: ["Horario", "Paquetes", "Equipo", "Ajustes", "Auditoría", "Bandeja"],
    role: "Dueña",
  },
} as const;

for (const [who, nav] of Object.entries(PHONE_NAV)) {
  test(`${who}: bottom bar on the phone, and a menu that does not repeat it`, async ({
    page,
  }) => {
    await enterDemo(page, who as keyof typeof PHONE_NAV);
    const bar = page.getByRole("navigation", { name: "Accesos rápidos" });
    // The inbox link may also say how many messages are unread.
    await expect(bar.getByRole("link")).toHaveText(
      nav.bar.map((label) => new RegExp(`^${label}(, \\d+ sin leer)?$`)),
    );

    await page.getByRole("button", { name: "Abrir menú" }).click();
    const menu = page.getByRole("dialog");
    await expect(menu).toContainText(`${nav.role} · Pulso Studio (demo)`);
    const more = menu.getByRole("navigation", { name: "Más" });
    if (nav.menu.length > 0)
      await expect(more.getByRole("link")).toHaveText([...nav.menu]);
    else await expect(more).toHaveCount(0);
    for (const label of nav.bar)
      await expect(
        menu.getByRole("link", { name: label, exact: true }),
      ).toHaveCount(0);
    await expect(
      menu.getByRole("link", { name: "Cambiar contraseña" }),
    ).toBeVisible();
    await expect(
      menu.getByRole("link", { name: "Política de privacidad" }),
    ).toBeVisible();
    await menu.getByRole("button", { name: "Salir" }).click();
    await expect(page).toHaveURL(/\/$/);
  });
}
