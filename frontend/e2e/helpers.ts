import { expect, type Locator, type Page } from "@playwright/test";

export type DemoRole = "cliente" | "coach" | "dueña";

export async function enterDemo(page: Page, role: DemoRole): Promise<void> {
  await page.goto("/");
  await page
    .getByRole("button", { name: new RegExp(`Entrar como .* · ${role}`) })
    .click();
  const home =
    role === "cliente"
      ? "/reservar"
      : role === "coach"
        ? "/estudio"
        : "/estudio/panel";
  await expect(page).toHaveURL(new RegExp(`${home}$`));
}

/** The first card in the calendar that can still be booked (shows "N libres"). */
export function openClass(page: Page): Locator {
  return page
    .getByTestId("session-card")
    .filter({ hasText: /\d+ libres?$/ })
    .first();
}

export function uniqueEmail(prefix: string): string {
  return `${prefix}.${Date.now()}.${Math.floor(Math.random() * 1e6)}@example.com`;
}

export async function signIn(
  page: Page,
  slug: string,
  email: string,
  password: string,
): Promise<void> {
  await page.goto(`/e/${slug}`);
  await page.getByLabel("Correo").fill(email);
  await page.getByLabel("Contraseña").fill(password);
  await page.getByRole("button", { name: "Ingresar" }).click();
}

export async function signOut(
  page: Page,
  landing: RegExp = /\/ingresar$/,
): Promise<void> {
  // The previous route's layout can stay mounted (hidden) for a moment after a client-side
  // navigation, and a closing dialog hides the page, so wait for whichever control this screen
  // shows: "Salir" in the header, or on phones the menu that holds it.
  const exit = page
    .getByRole("button", { name: "Salir" })
    .filter({ visible: true });
  const menu = page
    .getByRole("button", { name: "Abrir menú" })
    .filter({ visible: true });
  await expect(exit.or(menu).first()).toBeVisible();
  if (!(await exit.first().isVisible())) await menu.click();
  await expect(exit).toHaveCount(1);
  await exit.click();
  await expect(page).toHaveURL(landing);
}

/**
 * Follow an in-app navigation link by its label, opening the side menu when the link is not on
 * screen (phones). In-app navigation keeps the session in memory: no extra token refresh.
 */
export async function navTo(page: Page, label: string): Promise<void> {
  // A menu that is still closing would offer links that vanish under the click.
  await expect(page.getByRole("dialog")).toHaveCount(0);
  const link = (scope: Locator) =>
    scope
      // The inbox link may also say how many messages are unread.
      .getByRole("link", { name: new RegExp(`^${label}(\\W*\\d+ sin leer)?$`) })
      .filter({ visible: true })
      .first();
  const onScreen = link(page.getByRole("navigation"));
  const menuButton = page
    .getByRole("button", { name: "Abrir menú" })
    .filter({ visible: true });
  // count() does not wait: let the shell render before deciding where the link lives.
  // On a phone the bottom bar shows its links and the menu holds only the rest.
  await expect(
    page.getByRole("navigation").filter({ visible: true }).first(),
  ).toBeVisible();
  if ((await onScreen.count()) > 0) {
    await onScreen.click();
    return;
  }
  await menuButton.click();
  const menu = page.getByRole("dialog");
  await expect(menu).toBeVisible();
  await link(menu).click();
}
