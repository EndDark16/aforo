// Capture every screen of the three demo roles at 375 px and 1366 px.
// Usage: node scripts/ux-screenshots.mjs <web base URL> <output dir>
// Demo sessions only read data (the one-click demo login issues a token, nothing else).
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { chromium } from "@playwright/test";

const [
  baseURL = "http://localhost:3000",
  outDir = "../docs/ux/screenshots/after",
] = process.argv.slice(2);

const VIEWPORTS = [
  { name: "375", width: 375, height: 812, isMobile: true, hasTouch: true },
  { name: "1366", width: 1366, height: 800, isMobile: false, hasTouch: false },
];

const SCHEDULE = process.env.SCHEDULE_ROUTE ?? "/estudio/horario";
// Optional comma-separated list of captures to take, e.g. ONLY=cliente-reservar,duena-panel
const ONLY = process.env.ONLY?.split(",").filter(Boolean);
// FULL_PAGE=0 keeps only what fits on the screen, for the product images of the home page.
const FULL_PAGE = process.env.FULL_PAGE !== "0";

const ROLES = {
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
      SCHEDULE,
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
};

function slugFor(route) {
  if (route === "/") return "inicio";
  return route.replace(/^\//, "").replace(/[/{}]/g, "-").replace(/-+$/, "");
}

async function demoLogin(context, role) {
  const response = await context.request.post(`${baseURL}/api/v1/demo/login`, {
    data: { role },
  });
  if (!response.ok())
    throw new Error(`demo login ${role}: ${response.status()}`);
  return (await response.json()).access_token;
}

async function resolve(context, token, route) {
  const headers = { Authorization: `Bearer ${token}` };
  if (route === "{client}") {
    const r = await context.request.get(`${baseURL}/api/v1/clients?limit=5`, {
      headers,
    });
    const body = await r.json();
    return `/estudio/clientes/${(body.items ?? body)[0].id}`;
  }
  if (route === "{class}") {
    const now = new Date();
    const from = new Date(now.getTime() - 12 * 3600e3).toISOString();
    const to = new Date(now.getTime() + 36 * 3600e3).toISOString();
    const r = await context.request.get(
      `${baseURL}/api/v1/sessions?from=${from}&to=${to}`,
      { headers },
    );
    const sessions = await r.json();
    const list = sessions.items ?? sessions;
    const pick =
      list.find((s) => s.booked_count > 0 && new Date(s.starts_at) < now) ??
      list[0];
    return `/estudio/clases/${pick.id}`;
  }
  return route;
}

const browser = await chromium.launch();
for (const viewport of VIEWPORTS) {
  for (const [roleName, role] of Object.entries(ROLES)) {
    const context = await browser.newContext({
      viewport: { width: viewport.width, height: viewport.height },
      isMobile: viewport.isMobile,
      hasTouch: viewport.hasTouch,
      deviceScaleFactor: 1,
      locale: "es-CO",
      reducedMotion: "reduce",
      timezoneId: "America/Bogota",
    });
    const token = role.demo ? await demoLogin(context, role.demo) : null;
    const page = await context.newPage();
    for (const route of role.routes) {
      if (ONLY && !ONLY.includes(`${roleName}-${slugFor(route)}`)) continue;
      const target = token ? await resolve(context, token, route) : route;
      await page.goto(`${baseURL}${target}`, { waitUntil: "networkidle" });
      await page.waitForTimeout(800);
      const dir = path.join(outDir, viewport.name);
      await mkdir(dir, { recursive: true });
      const file = path.join(dir, `${roleName}-${slugFor(route)}.jpg`);
      await page.screenshot({
        path: file,
        fullPage: FULL_PAGE,
        type: "jpeg",
        quality: 70,
      });
      console.log(file);
    }
    await context.close();
  }
}
await browser.close();
