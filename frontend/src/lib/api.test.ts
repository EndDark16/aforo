import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

type FetchArgs = [input: string, init?: RequestInit];

function json(
  status: number,
  body: unknown,
  headers: Record<string, string> = {},
): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

const SESSION = {
  access_token: "token-1",
  token_type: "bearer",
  expires_in: 900,
  user: { id: "u1", email: "a@example.com", full_name: "Ana" },
  studio: {
    id: "s1",
    slug: "pulso-demo",
    name: "Pulso",
    timezone: "America/Bogota",
  },
  role: "client",
  must_change_password: false,
};

async function freshApi() {
  vi.resetModules();
  return import("./api");
}

let fetchMock: ReturnType<
  typeof vi.fn<(...args: FetchArgs) => Promise<Response>>
>;

function setHint(present: boolean) {
  document.cookie = present
    ? "aforo_session=1; path=/"
    : "aforo_session=; path=/; max-age=0";
}

beforeEach(() => {
  setHint(true);
  fetchMock = vi.fn<(...args: FetchArgs) => Promise<Response>>();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("api()", () => {
  it("restores the session from the refresh cookie before the first authenticated call", async () => {
    const { api } = await freshApi();
    fetchMock
      .mockResolvedValueOnce(json(200, SESSION))
      .mockResolvedValueOnce(json(200, { ok: true }));
    await expect(api("/v1/me")).resolves.toEqual({ ok: true });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/auth/refresh");
    const headers = fetchMock.mock.calls[1][1]?.headers as Record<
      string,
      string
    >;
    expect(headers.Authorization).toBe("Bearer token-1");
  });

  it("refreshes once and retries when the access token has expired", async () => {
    const { api, setSession } = await freshApi();
    setSession({ ...SESSION, access_token: "old" } as never);
    fetchMock
      .mockResolvedValueOnce(json(401, { code: "UNAUTHENTICATED" }))
      .mockResolvedValueOnce(json(200, SESSION))
      .mockResolvedValueOnce(json(200, [1, 2]));
    await expect(
      api("/v1/sessions", { query: { from: "a", to: undefined } }),
    ).resolves.toEqual([1, 2]);
    expect(fetchMock.mock.calls.map((c) => c[0])).toEqual([
      "/api/v1/sessions?from=a",
      "/api/v1/auth/refresh",
      "/api/v1/sessions?from=a",
    ]);
  });

  it("shares a single refresh between concurrent callers", async () => {
    const { refreshSession } = await freshApi();
    fetchMock.mockResolvedValue(json(200, SESSION));
    const [a, b] = await Promise.all([refreshSession(), refreshSession()]);
    expect(a).toEqual(b);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("raises problem+json errors with code, Spanish message and request id", async () => {
    const { api, ApiError, setSession } = await freshApi();
    setSession(SESSION as never);
    fetchMock.mockResolvedValueOnce(
      json(
        409,
        { code: "SESSION_FULL", detail: "full" },
        { "x-request-id": "req-9" },
      ),
    );
    const error = await api("/v1/bookings", {
      method: "POST",
      body: {},
      idempotencyKey: "k-1",
    }).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 409,
      code: "SESSION_FULL",
      message: "La clase está llena.",
      requestId: "req-9",
    });
    const init = fetchMock.mock.calls[0][1];
    expect((init?.headers as Record<string, string>)["Idempotency-Key"]).toBe(
      "k-1",
    );
    expect(init?.body).toBe("{}");
  });

  it("reports network failures as NETWORK_ERROR", async () => {
    const { api, setSession } = await freshApi();
    setSession(SESSION as never);
    fetchMock.mockRejectedValueOnce(new TypeError("offline"));
    await expect(api("/v1/me")).rejects.toMatchObject({
      status: 0,
      code: "NETWORK_ERROR",
    });
  });

  it("waits for Retry-After when the refresh is rate limited instead of signing out", async () => {
    vi.useFakeTimers();
    try {
      const { refreshSession, hasAccessToken } = await freshApi();
      fetchMock
        .mockResolvedValueOnce(
          json(429, { code: "RATE_LIMITED" }, { "retry-after": "2" }),
        )
        .mockResolvedValueOnce(json(200, SESSION));
      const pending = refreshSession();
      await vi.advanceTimersByTimeAsync(1999);
      expect(fetchMock).toHaveBeenCalledTimes(1);
      await vi.advanceTimersByTimeAsync(1);
      await expect(pending).resolves.toMatchObject({ access_token: "token-1" });
      expect(hasAccessToken()).toBe(true);
    } finally {
      vi.useRealTimers();
    }
  });

  it("skips the silent refresh for anonymous visitors (no session hint cookie)", async () => {
    setHint(false);
    const { refreshSession, api } = await freshApi();
    await expect(refreshSession()).resolves.toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
    fetchMock.mockResolvedValueOnce(json(200, { ok: true }));
    await expect(api("/v1/public", { auth: false })).resolves.toEqual({
      ok: true,
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/public");
  });

  it("forgets an in-memory token when the hint cookie is gone", async () => {
    const { refreshSession, hasAccessToken, setSession } = await freshApi();
    setSession(SESSION as never);
    setHint(false);
    await expect(refreshSession()).resolves.toBeNull();
    expect(hasAccessToken()).toBe(false);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("notifies listeners and forgets the token when the refresh is rejected", async () => {
    const { onSessionChange, refreshSession, hasAccessToken, setSession } =
      await freshApi();
    setSession(SESSION as never);
    const seen: unknown[] = [];
    const stop = onSessionChange((s) => seen.push(s));
    fetchMock.mockResolvedValueOnce(json(401, { code: "UNAUTHENTICATED" }));
    await expect(refreshSession()).resolves.toBeNull();
    expect(hasAccessToken()).toBe(false);
    expect(seen).toEqual([null]);
    stop();
  });

  it("renews the access token a minute before it expires", async () => {
    vi.useFakeTimers();
    try {
      const { setSession } = await freshApi();
      fetchMock.mockResolvedValue(
        json(200, { ...SESSION, access_token: "token-2" }),
      );
      setSession(SESSION as never);
      await vi.advanceTimersByTimeAsync((900 - 61) * 1000);
      expect(fetchMock).not.toHaveBeenCalled();
      await vi.advanceTimersByTimeAsync(1000);
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/auth/refresh",
        expect.objectContaining({ method: "POST" }),
      );
      setSession(null);
      fetchMock.mockClear();
      await vi.advanceTimersByTimeAsync(2000 * 1000);
      expect(fetchMock).not.toHaveBeenCalled();
    } finally {
      vi.useRealTimers();
    }
  });

  it("reports server trouble on network errors and gateway failures", async () => {
    const { api, onServerTrouble, setSession } = await freshApi();
    setSession(SESSION as never);
    const trouble = vi.fn();
    const stop = onServerTrouble(trouble);
    fetchMock.mockResolvedValueOnce(json(503, {}));
    await expect(api("/v1/me")).rejects.toMatchObject({ status: 503 });
    fetchMock.mockRejectedValueOnce(new TypeError("offline"));
    await expect(api("/v1/me")).rejects.toMatchObject({ status: 0 });
    fetchMock.mockResolvedValueOnce(json(404, { code: "NOT_FOUND" }));
    await expect(api("/v1/me")).rejects.toMatchObject({ status: 404 });
    expect(trouble).toHaveBeenCalledTimes(2);
    stop();
  });

  it("does not send credentials headers on public calls and handles empty bodies", async () => {
    const { api } = await freshApi();
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(
      api("/v1/demo/login", { method: "POST", auth: false }),
    ).resolves.toBeNull();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(
      (fetchMock.mock.calls[0][1]?.headers as Record<string, string>)
        .Authorization,
    ).toBeUndefined();
  });
});
