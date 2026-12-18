import { describe, expect, it } from "vitest";

import { bookingWindow } from "./booking";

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
