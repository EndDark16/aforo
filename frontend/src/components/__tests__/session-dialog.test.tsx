import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState, type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SessionDialog } from "@/components/client/session-dialog";
import { ApiError } from "@/lib/api";
import type { ClassSession } from "@/lib/types";

const apiMock = vi.hoisted(() => vi.fn());
const toastMock = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn() }));

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  api: apiMock,
}));
vi.mock("@/lib/auth", () => ({
  useAuth: () => ({ timezone: "America/Bogota" }),
}));
vi.mock("sonner", () => ({ toast: toastMock }));

const NOW = new Date("2026-12-17T12:00:00Z");

function session(overrides: Partial<ClassSession> = {}): ClassSession {
  return {
    id: "s-1",
    class_type_id: "t-1",
    class_name: "Spinning",
    color: "#c4502f",
    template_id: null,
    coach_id: null,
    coach_name: "Andrés",
    starts_at: "2026-12-18T11:00:00Z",
    ends_at: "2026-12-18T11:45:00Z",
    capacity: 12,
    booked_count: 4,
    spots_left: 8,
    status: "scheduled",
    attendance_taken: false,
    booking_opens_at: "2026-12-11T11:00:00Z",
    booking_closes_at: "2026-12-18T10:00:00Z",
    my_booking_id: null,
    my_booking_status: null,
    my_waitlist_id: null,
    my_waitlist_status: null,
    my_waitlist_position: null,
    my_offer_expires_at: null,
    waitlist_count: null,
    ...overrides,
  };
}

function renderDialog(s: ClassSession, onClose = vi.fn()) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  render(<SessionDialog session={s} onClose={onClose} />, { wrapper });
  return { client, onClose };
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(NOW);
});
afterEach(() => {
  vi.useRealTimers();
  apiMock.mockReset();
  toastMock.error.mockReset();
  toastMock.success.mockReset();
});

describe("SessionDialog", () => {
  it("books with an idempotency key and closes", async () => {
    apiMock.mockResolvedValue({ id: "b-1" });
    const { onClose } = renderDialog(session());
    await userEvent.click(
      screen.getByRole("button", { name: "Reservar (1 crédito)" }),
    );
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    const [path, options] = apiMock.mock.calls[0];
    expect(path).toBe("/v1/bookings");
    expect(options).toMatchObject({
      method: "POST",
      body: { session_id: "s-1" },
    });
    expect(options.idempotencyKey).toMatch(/[0-9a-f-]{36}/);
  });

  it("updates the calendar optimistically and rolls back when the class filled up", async () => {
    let reject: (error: Error) => void = () => undefined;
    apiMock.mockImplementation(
      (path: string) =>
        new Promise((_, fail) => {
          if (path === "/v1/bookings") reject = fail;
        }),
    );
    const original = session();
    const { client, onClose } = renderDialog(original);
    client.setQueryData(["sessions", "week"], [original]);
    client.setQueryData(["me"], { credits_available: 3 });

    await userEvent.click(
      screen.getByRole("button", { name: "Reservar (1 crédito)" }),
    );
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(
      client.getQueryData<ClassSession[]>(["sessions", "week"])?.[0],
    ).toMatchObject({
      my_booking_status: "confirmed",
      spots_left: 7,
      booked_count: 5,
    });
    expect(client.getQueryData(["me"])).toEqual({ credits_available: 2 });

    reject(new ApiError(409, { code: "SESSION_FULL" }, null));
    await waitFor(() =>
      expect(toastMock.error).toHaveBeenCalledWith(
        "La clase se llenó. ¿Quieres entrar a la lista de espera?",
        expect.objectContaining({
          action: expect.objectContaining({ label: "Unirme" }),
        }),
      ),
    );
    expect(
      client.getQueryData<ClassSession[]>(["sessions", "week"])?.[0],
    ).toEqual(original);
    expect(client.getQueryData(["me"])).toEqual({ credits_available: 3 });

    // The toast's action joins the waitlist for that same class.
    apiMock.mockResolvedValue({ id: "w-9", queue_position: 1 });
    const { action } = toastMock.error.mock.calls[0][1] as {
      action: { onClick: () => void };
    };
    action.onClick();
    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith("/v1/sessions/s-1/waitlist", {
        method: "POST",
      }),
    );
  });

  it("keeps the idempotency key when the dialog closes before the request is sent", async () => {
    // Regression: closing the dialog optimistically renewed the memoized key, so the
    // request went out without an Idempotency-Key and the API answered 400.
    apiMock.mockResolvedValue({ id: "b-1", credits_available: 2 });
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    function Harness() {
      const [current, setCurrent] = useState<ClassSession | null>(session());
      return (
        <SessionDialog session={current} onClose={() => setCurrent(null)} />
      );
    }
    render(
      <QueryClientProvider client={client}>
        <Harness />
      </QueryClientProvider>,
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Reservar (1 crédito)" }),
    );
    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        "/v1/bookings",
        expect.objectContaining({
          idempotencyKey: expect.stringMatching(/^[0-9a-f-]{36}$/),
        }),
      ),
    );
    await waitFor(() => expect(toastMock.success).toHaveBeenCalled());
  });

  it("shows other API errors with their Spanish message", async () => {
    apiMock.mockRejectedValue(
      new ApiError(403, { code: "CLIENT_BLOCKED" }, null),
    );
    renderDialog(session());
    await userEvent.click(
      screen.getByRole("button", { name: "Reservar (1 crédito)" }),
    );
    await waitFor(() => expect(toastMock.error).toHaveBeenCalledTimes(1));
    expect(toastMock.error.mock.calls[0][0]).toMatch(/bloquead/i);
  });

  it("offers the waitlist when the class is full", () => {
    renderDialog(
      session({ spots_left: 0, booked_count: 12, waitlist_count: 3 }),
    );
    expect(screen.getByText(/Clase llena · 3 en espera/)).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Unirme a la lista de espera" }),
    ).toBeInTheDocument();
  });

  it("does not offer booking outside the booking window", () => {
    renderDialog(session({ booking_closes_at: "2026-12-17T11:00:00Z" }));
    expect(
      screen.getByText("Las reservas para esta clase ya cerraron."),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /Reservar/ }),
    ).not.toBeInTheDocument();
  });

  it("says when booking opens for classes too far ahead", () => {
    renderDialog(session({ booking_opens_at: "2026-12-18T12:00:00Z" }));
    expect(
      screen.getByText(
        /Las reservas abren el viernes 18 de diciembre a las 7:00 a\. m\./,
      ),
    ).toBeInTheDocument();
  });

  it("warns that a late cancellation keeps the credit", async () => {
    apiMock.mockResolvedValue({
      upcoming: [
        {
          id: "b-1",
          class_name: "Yoga",
          starts_at: "2026-12-17T11:00:00Z",
          late_cancel_from: "2026-12-17T05:00:00Z",
        },
      ],
      waitlist: [],
      past: [],
    });
    renderDialog(
      session({ my_booking_id: "b-1", my_booking_status: "confirmed" }),
    );
    expect(
      await screen.findByRole("button", { name: "Cancelar sin devolución" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/no se devuelve el crédito/)).toBeInTheDocument();
  });

  it("lets a client accept a live offer", async () => {
    apiMock.mockResolvedValue({ id: "w-1", status: "accepted" });
    renderDialog(
      session({
        spots_left: 0,
        my_waitlist_id: "w-1",
        my_waitlist_status: "offered",
        my_offer_expires_at: "2026-12-17T12:20:00Z",
      }),
    );
    expect(screen.getByText("20:00")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Aceptar cupo" }));
    await waitFor(() =>
      expect(apiMock).toHaveBeenCalledWith(
        "/v1/waitlist/w-1/accept",
        expect.objectContaining({ method: "POST" }),
      ),
    );
  });
});
