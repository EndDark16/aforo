import { describe, expect, it } from "vitest";

import { isStillAhead, splitDay } from "./calendar";
import type { ClassSession } from "./types";

const NOW = new Date("2026-12-18T15:00:00Z").getTime(); // 10:00 a. m. in Bogotá

function session(
  id: string,
  startsAt: string,
  extra: Partial<ClassSession> = {},
): ClassSession {
  const start = new Date(startsAt);
  return {
    id,
    class_type_id: "t",
    class_name: id,
    color: "#000",
    template_id: null,
    coach_id: null,
    coach_name: null,
    starts_at: start.toISOString(),
    ends_at: new Date(start.getTime() + 50 * 60_000).toISOString(),
    capacity: 10,
    booked_count: 3,
    spots_left: 7,
    waitlist_count: 0,
    status: "scheduled",
    attendance_taken: false,
    booking_opens_at: "2026-12-11T00:00:00Z",
    booking_closes_at: new Date(start.getTime() - 60 * 60_000).toISOString(),
    ...extra,
  } as ClassSession;
}

describe("splitDay", () => {
  it("puts the next bookable classes first and tucks finished ones away", () => {
    const day = [
      session("evening", "2026-12-18T23:00:00Z"),
      session("early", "2026-12-18T11:00:00Z", { status: "completed" }),
      session("noon", "2026-12-18T17:00:00Z"),
      session("seven", "2026-12-18T12:00:00Z"),
    ];
    const { ahead, earlier } = splitDay(day, NOW);
    expect(ahead.map((s) => s.id)).toEqual(["noon", "evening"]);
    expect(earlier.map((s) => s.id)).toEqual(["early", "seven"]);
  });

  it("treats a class whose booking window already closed as earlier", () => {
    const closing = session("soon", "2026-12-18T15:30:00Z");
    expect(isStillAhead(closing, NOW)).toBe(false);
  });

  it("keeps the client's own booking or waitlist spot ahead until the class ends", () => {
    const started = session("mine", "2026-12-18T14:40:00Z", {
      my_booking_status: "confirmed",
    });
    expect(isStillAhead(started, NOW)).toBe(true);
    const offer = session("offer", "2026-12-18T15:30:00Z", {
      my_waitlist_status: "offered",
    });
    expect(isStillAhead(offer, NOW)).toBe(true);
    const over = session("over", "2026-12-18T12:00:00Z", {
      my_booking_status: "confirmed",
    });
    expect(isStillAhead(over, NOW)).toBe(false);
  });

  it("never offers cancelled classes", () => {
    const cancelled = session("x", "2026-12-18T20:00:00Z", {
      status: "cancelled",
    });
    expect(isStillAhead(cancelled, NOW)).toBe(false);
  });
});
