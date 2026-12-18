import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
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
  return { onClose };
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(NOW);
});
afterEach(() => {
  vi.useRealTimers();
  apiMock.mockReset();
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

  it("shows the API error in Spanish and stays open", async () => {
    apiMock.mockRejectedValue(
      new ApiError(409, { code: "SESSION_FULL" }, null),
    );
    const { onClose } = renderDialog(session());
    await userEvent.click(
      screen.getByRole("button", { name: "Reservar (1 crédito)" }),
    );
    await waitFor(() =>
      expect(toastMock.error).toHaveBeenCalledWith("La clase está llena."),
    );
    expect(onClose).not.toHaveBeenCalled();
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
      upcoming: [{ id: "b-1", late_cancel_from: "2026-12-17T05:00:00Z" }],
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
