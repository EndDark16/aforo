import { readFile } from "node:fs/promises";

import type { Page, TestInfo } from "@playwright/test";

import { PASSWORD } from "../api";
import { expect, test } from "../fixtures";
import { navTo, signIn, signOut } from "../helpers";
import { loadState, sessionFile, type SmokeState } from "./state";

/**
 * Walks the three roles through the e2e-smoke studio. Safe to run against production: it never
 * signs in to the public demo, and the teardown project proves the demo got no new data.
 *
 * Production allows 10 sign-ins per minute per IP, so the desktop walk signs in through the form
 * and keeps the session; the mobile walk resumes it from the cookie and is the one that signs out.
 */

type Role = "owner" | "coach" | "client";
const HOME: Record<Role, string> = {
  owner: "/estudio/panel",
  coach: "/estudio",
  client: "/reservar",
};

const mobile = (info: TestInfo) => info.project.name === "smoke-mobile";

async function enter(
  page: Page,
  state: SmokeState,
  role: Role,
  info: TestInfo,
) {
  if (mobile(info)) {
    const saved = JSON.parse(await readFile(sessionFile(role), "utf-8")) as {
      cookies: Parameters<ReturnType<Page["context"]>["addCookies"]>[0];
    };
    await page.context().addCookies(saved.cookies);
    await page.goto(HOME[role]);
  } else {
    await signIn(page, state.slug, state[role], PASSWORD);
  }
  await expect(page).toHaveURL(new RegExp(`${HOME[role]}$`));
}

async function leave(page: Page, role: Role, info: TestInfo) {
  if (mobile(info)) {
    await signOut(page);
  } else {
    await page.context().storageState({ path: sessionFile(role) });
  }
}

const OWNER_PAGES: [label: string, url: RegExp][] = [
  ["Clases", /\/estudio$/],
  ["Clientes", /\/estudio\/clientes$/],
  ["Ventas", /\/estudio\/ventas$/],
  ["Horario", /\/estudio\/(horario|catalogo)$/],
  ["Paquetes", /\/estudio\/paquetes$/],
  ["Equipo", /\/estudio\/equipo$/],
  ["Ajustes", /\/estudio\/ajustes$/],
  ["Auditoría", /\/estudio\/auditoria$/],
  ["Panel", /\/estudio\/panel$/],
];

test("the owner walks every staff page and opens the client's file", async ({
  page,
}, info) => {
  const state = await loadState();
  await enter(page, state, "owner", info);
  for (const [label, url] of OWNER_PAGES) {
    await navTo(page, label);
    await expect(page).toHaveURL(url);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  }
  await navTo(page, "Clientes");
  await page.getByRole("link", { name: "Cliente Smoke" }).first().click();
  await expect(page).toHaveURL(/\/estudio\/clientes\/[0-9a-f-]+$/);
  await expect(page.getByTestId("client-credits")).toHaveText("4");
  await leave(page, "owner", info);
});

test("the coach opens today's class roster", async ({ page }, info) => {
  const state = await loadState();
  await enter(page, state, "coach", info);
  await page
    .getByTestId("upcoming-class")
    .filter({ hasText: state.className })
    .first()
    .click();
  await expect(page).toHaveURL(/\/estudio\/clases\//);
  await expect(page.getByText(state.className).first()).toBeVisible();
  await leave(page, "coach", info);
});

test("the client books, cancels on time and sees the refund", async ({
  page,
}, info) => {
  const state = await loadState();
  await enter(page, state, "client", info);
  await expect(page.getByText("Tienes 4 créditos disponibles.")).toBeVisible();
  await page
    .getByTestId("session-card")
    .filter({ hasText: state.className })
    .first()
    .click();
  await page.getByRole("button", { name: "Reservar (1 crédito)" }).click();
  await expect(page.getByText(/¡Reserva confirmada!/)).toBeVisible();

  await navTo(page, "Mis reservas");
  await page
    .getByTestId("booking-row")
    .filter({ hasText: state.className })
    .getByRole("button", { name: "Cancelar" })
    .click();
  await page.getByRole("button", { name: "Sí, cancelar" }).click();
  await expect(
    page.getByText("Reserva cancelada. Te devolvimos el crédito."),
  ).toBeVisible();

  await navTo(page, "Créditos");
  await expect(page.getByTestId("credits-available")).toHaveText("4");
  await navTo(page, "Bandeja");
  await expect(page).toHaveURL(/\/bandeja$/);
  await expect(
    page.getByRole("heading", { level: 1, name: "Bandeja" }),
  ).toBeVisible();
  await leave(page, "client", info);
});
