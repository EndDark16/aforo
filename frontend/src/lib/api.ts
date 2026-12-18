import { messageFor } from "./errors";
import type { AuthSession } from "./types";

/** All API calls go through the Next.js proxy (`/api/*` → FastAPI), so cookies stay first-party. */
export const API_BASE = "/api";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly body: Record<string, unknown>;
  readonly requestId: string | null;

  constructor(
    status: number,
    body: Record<string, unknown>,
    requestId: string | null,
  ) {
    const code =
      typeof body.code === "string"
        ? body.code
        : status === 0
          ? "NETWORK_ERROR"
          : "INTERNAL_ERROR";
    super(
      messageFor(
        code,
        typeof body.detail === "string" ? body.detail : undefined,
      ),
    );
    this.status = status;
    this.code = code;
    this.body = body;
    this.requestId = requestId;
  }
}

type TokenListener = (session: AuthSession | null) => void;

let accessToken: string | null = null;
let refreshing: Promise<AuthSession | null> | null = null;
/** Whether the session has been restored (or found missing) once since the page loaded. */
let restored = false;
const listeners = new Set<TokenListener>();

/** Refresh this long before the access token expires, so requests never race its expiry. */
export const REFRESH_AHEAD_SECONDS = 60;
let renewTimer: ReturnType<typeof setTimeout> | null = null;

export function setSession(session: AuthSession | null): void {
  accessToken = session?.access_token ?? null;
  if (renewTimer) clearTimeout(renewTimer);
  renewTimer = null;
  if (session) {
    const seconds = Math.max(5, session.expires_in - REFRESH_AHEAD_SECONDS);
    renewTimer = setTimeout(() => void refreshSession(), seconds * 1000);
  }
  listeners.forEach((listener) => listener(session));
}

type TroubleListener = () => void;
const troubleListeners = new Set<TroubleListener>();

/** Called when the API looks unreachable or asleep (network error or 502/503/504 from the proxy). */
export function onServerTrouble(listener: TroubleListener): () => void {
  troubleListeners.add(listener);
  return () => troubleListeners.delete(listener);
}

function reportTrouble(): void {
  troubleListeners.forEach((listener) => listener());
}

export function onSessionChange(listener: TokenListener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function hasAccessToken(): boolean {
  return accessToken !== null;
}

async function parse(response: Response): Promise<unknown> {
  if (response.status === 204) return null;
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return { detail: text };
  }
}

/** Longest wait honoured for a rate-limited refresh before giving up (ms). */
export const MAX_REFRESH_WAIT_MS = 30_000;

/** Readable companion of the httpOnly refresh cookie, set and cleared by the API. */
export const SESSION_HINT_COOKIE = "aforo_session";

/**
 * Whether the browser may hold a refresh cookie. Anonymous visitors have no hint, so the
 * silent refresh is skipped instead of producing a 401 in the console.
 */
export function mayHaveSession(): boolean {
  if (typeof document === "undefined") return true;
  return document.cookie
    .split(";")
    .some((part) => part.trim().startsWith(`${SESSION_HINT_COOKIE}=`));
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Exchange the httpOnly refresh cookie for a new access token (single flight).
 * A 429 is not a signed-out user: wait for Retry-After once and try again instead of
 * dropping the session (several tabs or people behind one IP share the per-IP budget).
 */
export function refreshSession(): Promise<AuthSession | null> {
  refreshing ??= (async () => {
    try {
      if (!mayHaveSession()) {
        if (accessToken) setSession(null);
        return null;
      }
      const post = () =>
        fetch(`${API_BASE}/v1/auth/refresh`, {
          method: "POST",
          credentials: "same-origin",
        });
      let response = await post();
      if (response.status === 429) {
        const seconds = Number(response.headers.get("retry-after") ?? "1");
        await sleep(Math.min(MAX_REFRESH_WAIT_MS, Math.max(1, seconds) * 1000));
        response = await post();
      }
      if (!response.ok) {
        setSession(null);
        return null;
      }
      const session = (await response.json()) as AuthSession;
      setSession(session);
      return session;
    } catch {
      return null;
    } finally {
      restored = true;
      refreshing = null;
    }
  })();
  return refreshing;
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  query?: Record<string, string | number | boolean | null | undefined>;
  /** Sends an Idempotency-Key; pass the same key when retrying the same user action. */
  idempotencyKey?: string;
  auth?: boolean;
}

export async function api<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const { method = "GET", body, query, idempotencyKey, auth = true } = options;
  const url = new URL(`${API_BASE}${path}`, "http://placeholder");
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== null && value !== undefined && value !== "")
      url.searchParams.set(key, String(value));
  }
  const target = `${url.pathname}${url.search}`;

  const send = async (): Promise<Response> => {
    const headers: Record<string, string> = { Accept: "application/json" };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (idempotencyKey) headers["Idempotency-Key"] = idempotencyKey;
    if (auth && accessToken) headers.Authorization = `Bearer ${accessToken}`;
    return fetch(target, {
      method,
      headers,
      credentials: "same-origin",
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  };

  let response: Response;
  try {
    // On a fresh page load the access token lives only in the refresh cookie: restore it first
    // instead of sending a request that is certain to fail with 401.
    if (auth && !accessToken && !restored) await refreshSession();
    response = await send();
    if (response.status === 401 && auth && !path.startsWith("/v1/auth/")) {
      const renewed = await refreshSession();
      if (renewed) response = await send();
    }
  } catch {
    reportTrouble();
    throw new ApiError(0, {}, null);
  }
  if (response.status >= 502 && response.status <= 504) reportTrouble();
  const data = await parse(response);
  if (!response.ok) {
    throw new ApiError(
      response.status,
      (data ?? {}) as Record<string, unknown>,
      response.headers.get("x-request-id"),
    );
  }
  return data as T;
}

export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}
