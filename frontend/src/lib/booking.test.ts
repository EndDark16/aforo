import { describe, expect, it } from "vitest";

import {
  bookingWindow,
  cancelDeadline,
  cancelsLate,
  groupLotsByExpiry,
  historyNote,
} from "./booking";

const session = {
  status: "scheduled",
  booking_opens_at: "2026-12-10T12:00:00Z",
  booking_closes_at: "2026-12-17T11:00:00Z",
};
const at = (iso: string) => new Date(iso).getTime();

describe("bookingWindow", () => {
  it("is open inside [opens, closes)", () => {
    expect(bookingWindow(session, at("2026-12-10T12:00:00Z"))).toBe("open");
    expect(bookingWindow(session, at("2026-12-17T10:59:59Z"))).toBe("open");
  });

  it("is not open yet before the window and closed at its end", () => {
    expect(bookingWindow(session, at("2026-12-10T11:59:59Z"))).toBe("not_yet");
    expect(bookingWindow(session, at("2026-12-17T11:00:00Z"))).toBe("closed");
  });

  it("is closed for sessions that are no longer scheduled", () => {
    expect(
      bookingWindow(
        { ...session, status: "cancelled" },
        at("2026-12-12T00:00:00Z"),
      ),
    ).toBe("closed");
    expect(
      bookingWindow(
        { ...session, status: "completed" },
        at("2026-12-12T00:00:00Z"),
      ),
    ).toBe("closed");
  });

  it("treats a missing window as open", () => {
    expect(
      bookingWindow(
        {
          status: "scheduled",
          booking_opens_at: null,
          booking_closes_at: null,
        },
        0,
      ),
    ).toBe("open");
  });
});

describe("cancellation wording", () => {
  const booking = { late_cancel_from: "2026-12-17T17:30:00Z" };

  it("names the deadline in the studio's time", () => {
    expect(cancelDeadline(booking, "America/Bogota")).toBe(
      "Puedes cancelar sin perder el crédito hasta el jue 17 dic, 12:30 p. m.",
    );
    expect(cancelDeadline({ late_cancel_from: null }, "America/Bogota")).toBe(
      null,
    );
  });

  it("is late from the deadline on", () => {
    const deadline = new Date(booking.late_cancel_from).getTime();
    expect(cancelsLate(booking, deadline - 1)).toBe(false);
    expect(cancelsLate(booking, deadline)).toBe(true);
  });

  it("explains each cancellation in the history", () => {
    expect(historyNote("cancelled")).toBe(
      "Cancelada a tiempo · crédito devuelto",
    );
    expect(historyNote("late_cancelled")).toBe(
      "Cancelada tarde · sin devolución",
    );
    expect(historyNote("attended")).toBe(null);
  });
});

describe("groupLotsByExpiry", () => {
  it("adds up live credits that expire the same local day", () => {
    const groups = groupLotsByExpiry(
      [
        { remaining: 5, expired: false, expires_at: "2027-01-18T04:59:59Z" },
        { remaining: 3, expired: false, expires_at: "2027-01-17T20:00:00Z" },
        { remaining: 2, expired: false, expires_at: "2027-01-10T04:59:59Z" },
        { remaining: 4, expired: true, expires_at: "2026-12-01T04:59:59Z" },
        { remaining: 0, expired: false, expires_at: "2027-02-01T04:59:59Z" },
      ],
      "America/Bogota",
    );
    expect(groups.map((g) => [g.key, g.remaining])).toEqual([
      ["2027-01-09", 2],
      ["2027-01-17", 8],
    ]);
  });
});
