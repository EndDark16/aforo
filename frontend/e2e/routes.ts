import { expect, type Page } from "@playwright/test";

/** Every screen of the app, by who sees it. `{class}` and `{client}` stand for a detail page. */
export const ROLE_ROUTES = {
  anonimo: {
    demo: null,
    routes: [
      "/",
      "/ingresar",
      "/registro",
      "/e/pulso-demo",
      "/e/pulso-demo/registro",
      "/e/no-existe",
      "/privacidad",
    ],
  },
  cliente: {
    demo: "client",
    routes: [
      "/reservar",
      "/mis-reservas",
      "/creditos",
      "/bandeja",
      "/cambiar-clave",
    ],
  },
  coach: { demo: "coach", routes: ["/estudio", "{class}", "/bandeja"] },
  duena: {
    demo: "owner",
    routes: [
      "/estudio/panel",
      "/estudio",
      "/estudio/catalogo",
      "/estudio/clientes",
      "{client}",
      "/estudio/ventas",
      "/estudio/paquetes",
      "/estudio/equipo",
      "/estudio/ajustes",
      "/estudio/auditoria",
      "{class}",
      "/bandeja",
    ],
  },
} as const;

export type Role = keyof typeof ROLE_ROUTES;

export const VIEWPORTS = [
  { width: 375, height: 812 },
  { width: 1366, height: 800 },
] as const;

/** Signs in as a demo role through the one-click demo login; returns the access token. */
export async function demoSession(page: Page, role: Role): Promise<string> {
  const demo = ROLE_ROUTES[role].demo;
  if (demo === null) return "";
  const response = await page.request.post("/api/v1/demo/login", {
    data: { role: demo },
  });
  expect(response.ok(), `demo login ${demo}`).toBe(true);
  return ((await response.json()) as { access_token: string }).access_token;
}

/** Turns `{class}` and `{client}` into a real detail page of the demo. */
export async function resolveRoute(
  page: Page,
  token: string,
  route: string,
): Promise<string> {
  const headers = { Authorization: `Bearer ${token}` };
  if (route === "{client}") {
    const r = await page.request.get("/api/v1/clients?limit=5", { headers });
    const body = (await r.json()) as { items: { user_id: string }[] };
    return `/estudio/clientes/${body.items[0].user_id}`;
  }
  if (route === "{class}") {
    const now = Date.now();
    const from = new Date(now - 12 * 3600e3).toISOString();
    const to = new Date(now + 36 * 3600e3).toISOString();
    const r = await page.request.get(
      `/api/v1/sessions?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`,
      { headers },
    );
    const sessions = (await r.json()) as {
      id: string;
      booked_count: number;
      starts_at: string;
    }[];
    const pick =
      sessions.find(
        (s) => s.booked_count > 0 && Date.parse(s.starts_at) < now,
      ) ?? sessions[0];
    return `/estudio/clases/${pick.id}`;
  }
  return route;
}

/** Waits until the page shows its content: the main area, no requests and no loading placeholders. */
export async function settle(page: Page): Promise<void> {
  await expect(page.locator("main").first()).toBeVisible();
  await page.waitForLoadState("networkidle");
  await expect(page.locator('[data-slot="skeleton"]')).toHaveCount(0);
}
