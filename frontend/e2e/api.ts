import { expect, type APIRequestContext } from "@playwright/test";
import { formatInTimeZone } from "date-fns-tz";

/** The API itself (not the /api proxy): tests prepare data through it and drive the browser for the rest. */
export const API_URL = process.env.E2E_API_URL ?? "http://localhost:8000";
export const PASSWORD = "una-clave-segura-1";
/** Needed only by the e2e-smoke suite (purge and demo activity are internal, cron-only endpoints). */
export const JOBS_SECRET = process.env.JOBS_SECRET ?? "";
export const SMOKE_SLUG = "e2e-smoke";
const TZ = "America/Bogota";

export interface Actor {
  id: string;
  email: string;
  token: string;
}

export interface Fixture {
  slug: string;
  owner: Actor;
  sessionId: string;
  packageId: string;
  className: string;
}

let counter = 0;
const unique = (prefix: string) =>
  `${prefix}-${Date.now().toString(36)}-${(counter++).toString(36)}${Math.floor(Math.random() * 1e4)}`;

export async function call<T>(
  request: APIRequestContext,
  method: "GET" | "POST" | "PATCH",
  path: string,
  options: { token?: string; data?: unknown; idempotent?: boolean } = {},
): Promise<T> {
  const headers: Record<string, string> = {};
  if (options.token) headers.Authorization = `Bearer ${options.token}`;
  if (options.idempotent) headers["Idempotency-Key"] = crypto.randomUUID();
  const response = await request.fetch(`${API_URL}${path}`, {
    method,
    headers,
    data: options.data,
  });
  expect(
    response.ok(),
    `${method} ${path}: ${response.status()} ${await response.text()}`,
  ).toBe(true);
  return (await response.json()) as T;
}

function actorFrom(body: {
  access_token: string;
  user: { id: string; email: string };
}): Actor {
  return { id: body.user.id, email: body.user.email, token: body.access_token };
}

/**
 * A fresh studio with one class of capacity 1 starting in about 20 minutes, so the same class can be
 * booked (booking closes at start time here), waitlisted and have its attendance taken during the test.
 */
export async function createStudio(
  request: APIRequestContext,
  slug: string = unique("e2e"),
): Promise<Fixture> {
  const owner = actorFrom(
    await call(request, "POST", "/v1/auth/register-studio", {
      data: {
        studio_name: `Estudio ${slug}`,
        studio_slug: slug,
        owner: {
          full_name: "Dueña E2E",
          email: `${unique(slug)}.owner@example.com`,
          password: PASSWORD,
        },
      },
    }),
  );
  await call(request, "PATCH", "/v1/studio", {
    token: owner.token,
    data: { policies: { booking_closes_minutes: 0, cancel_cutoff_hours: 0 } },
  });
  const className = `Rodada ${slug.slice(-4)}`;
  const type = await call<{ id: string }>(request, "POST", "/v1/class-types", {
    token: owner.token,
    data: { name: className, default_capacity: 1, duration_min: 45 },
  });
  const pkg = await call<{ id: string }>(request, "POST", "/v1/packages", {
    token: owner.token,
    data: { name: "4 clases", credits: 4, validity_days: 30, price_cop: 80000 },
  });
  const start = new Date(Date.now() + 20 * 60_000);
  const isoWeekday = Number(formatInTimeZone(start, TZ, "i")); // 1 = Monday
  await call(request, "POST", "/v1/schedule-templates", {
    token: owner.token,
    data: {
      class_type_id: type.id,
      weekday: isoWeekday - 1,
      start_time: formatInTimeZone(start, TZ, "HH:mm"),
    },
  });
  await call(request, "POST", "/v1/schedule/generate", {
    token: owner.token,
    data: { weeks: 1 },
  });
  const sessions = await call<{ id: string }[]>(
    request,
    "GET",
    `/v1/sessions?from=${encodeURIComponent(new Date().toISOString())}&to=${encodeURIComponent(
      new Date(Date.now() + 2 * 3600_000).toISOString(),
    )}`,
    { token: owner.token },
  );
  expect(sessions).toHaveLength(1);
  return {
    slug,
    owner,
    sessionId: sessions[0].id,
    packageId: pkg.id,
    className,
  };
}

export async function registerClient(
  request: APIRequestContext,
  fx: Fixture,
  name: string,
  phone?: string,
): Promise<Actor> {
  const email = `${unique("client")}@example.com`;
  return actorFrom(
    await call(request, "POST", "/v1/auth/register", {
      data: {
        studio_slug: fx.slug,
        full_name: name,
        email,
        phone,
        password: PASSWORD,
        accept_privacy: true,
      },
    }),
  );
}

export async function createCoach(
  request: APIRequestContext,
  fx: Fixture,
): Promise<{ email: string; temporary: string }> {
  const email = `${unique("coach")}@example.com`;
  const body = await call<{ temporary_password: string }>(
    request,
    "POST",
    "/v1/coaches",
    {
      token: fx.owner.token,
      data: { full_name: "Coach E2E", email },
    },
  );
  return { email, temporary: body.temporary_password };
}

export async function sell(
  request: APIRequestContext,
  fx: Fixture,
  client: Actor,
): Promise<void> {
  await call(request, "POST", "/v1/purchases", {
    token: fx.owner.token,
    idempotent: true,
    data: { client_id: client.id, package_id: fx.packageId, method: "cash" },
  });
}

export async function book(
  request: APIRequestContext,
  client: Actor,
  sessionId: string,
): Promise<void> {
  await call(request, "POST", "/v1/bookings", {
    token: client.token,
    idempotent: true,
    data: { session_id: sessionId },
  });
}

export async function joinWaitlist(
  request: APIRequestContext,
  client: Actor,
  sessionId: string,
): Promise<void> {
  await call(request, "POST", `/v1/sessions/${sessionId}/waitlist`, {
    token: client.token,
  });
}

/** Any class id of the public demo studio, seen by one of its clients. */
export async function demoSessionId(
  request: APIRequestContext,
): Promise<string> {
  const demo = await call<{ access_token: string }>(
    request,
    "POST",
    "/v1/demo/login",
    { data: { role: "client" } },
  );
  const from = new Date().toISOString();
  const to = new Date(Date.now() + 7 * 86400_000).toISOString();
  const sessions = await call<{ id: string }[]>(
    request,
    "GET",
    `/v1/sessions?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`,
    { token: demo.access_token },
  );
  expect(sessions.length).toBeGreaterThan(0);
  return sessions[0].id;
}

export async function getStatus(
  request: APIRequestContext,
  path: string,
  token: string,
): Promise<number> {
  const response = await request.get(`${API_URL}${path}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  return response.status();
}

function jobsHeaders(): Record<string, string> {
  expect(
    JOBS_SECRET,
    "JOBS_SECRET is required by the e2e-smoke suite",
  ).not.toBe("");
  return { "X-Jobs-Secret": JOBS_SECRET };
}

/** Wipe the throwaway production studio (the API refuses to purge any other slug). */
export async function purgeSmokeStudio(
  request: APIRequestContext,
): Promise<void> {
  const response = await request.post(
    `${API_URL}/internal/jobs/purge-e2e-smoke`,
    { headers: jobsHeaders() },
  );
  expect(response.status(), await response.text()).toBe(200);
}

/** Rows that people created in pulso-demo since a moment, by kind. */
export async function demoActivity(
  request: APIRequestContext,
  since: string,
): Promise<Record<string, number>> {
  const response = await request.get(
    `${API_URL}/internal/demo-activity?since=${encodeURIComponent(since)}`,
    { headers: jobsHeaders() },
  );
  expect(response.status(), await response.text()).toBe(200);
  return (await response.json()) as Record<string, number>;
}

/** Sign in with the coach's temporary password and replace it, as the coach would on day one. */
export async function activateCoach(
  request: APIRequestContext,
  slug: string,
  coach: { email: string; temporary: string },
): Promise<void> {
  const login = await call<{ access_token: string }>(
    request,
    "POST",
    "/v1/auth/login",
    {
      data: {
        studio_slug: slug,
        email: coach.email,
        password: coach.temporary,
      },
    },
  );
  await call(request, "POST", "/v1/auth/change-password", {
    token: login.access_token,
    data: { current_password: coach.temporary, new_password: PASSWORD },
  });
}
