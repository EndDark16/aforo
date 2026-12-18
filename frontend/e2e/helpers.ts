import { expect, type Locator, type Page } from "@playwright/test";

export type DemoRole = "cliente" | "coach" | "dueña";

export async function enterDemo(page: Page, role: DemoRole): Promise<void> {
  await page.goto("/");
  await page
    .getByRole("button", { name: new RegExp(`Entrar como ${role}`) })
    .click();
  const home =
    role === "cliente"
      ? "/reservar"
      : role === "coach"
        ? "/estudio"
        : "/estudio/panel";
  await expect(page).toHaveURL(new RegExp(`${home}$`));
}

/** The first card in the calendar that can still be booked (shows "N cupos"). */
export function openClass(page: Page): Locator {
  return page
    .getByTestId("session-card")
    .filter({ hasText: /\d+ cupos?$/ })
    .first();
}

export function uniqueEmail(prefix: string): string {
  return `${prefix}.${Date.now()}.${Math.floor(Math.random() * 1e6)}@example.com`;
}
