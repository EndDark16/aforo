import { bookingWindow } from "@/lib/booking";
import type { ClassSession } from "@/lib/types";

/** Whether a client can still act on the class: book it, join its waitlist or use their spot. */
export function isStillAhead(session: ClassSession, now: number): boolean {
  if (session.status === "cancelled") return false;
  const mine =
    session.my_booking_status === "confirmed" ||
    session.my_waitlist_status === "waiting" ||
    session.my_waitlist_status === "offered";
  if (mine) return new Date(session.ends_at).getTime() > now;
  return bookingWindow(session, now) === "open";
}

/**
 * Today's classes for a client: the ones still ahead first (in time order), then those that ended,
 * started or closed, which the calendar dims and tucks behind "Ver clases anteriores".
 */
export function splitDay(
  sessions: ClassSession[],
  now: number,
): { ahead: ClassSession[]; earlier: ClassSession[] } {
  const byTime = [...sessions].sort(
    (a, b) => new Date(a.starts_at).getTime() - new Date(b.starts_at).getTime(),
  );
  return {
    ahead: byTime.filter((s) => isStillAhead(s, now)),
    earlier: byTime.filter((s) => !isStillAhead(s, now)),
  };
}

/** One-letter weekday labels for the phone day strip, Monday first. */
export const WEEKDAY_LETTERS = ["L", "M", "M", "J", "V", "S", "D"];
