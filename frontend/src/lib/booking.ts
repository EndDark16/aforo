import type { ClassSession } from "@/lib/types";

export type BookingWindow = "open" | "not_yet" | "closed";

/** Where `now` falls in the session's booking window (rule 9), mirroring the API's check. */
export function bookingWindow(
  session: Pick<
    ClassSession,
    "status" | "booking_opens_at" | "booking_closes_at"
  >,
  now: number,
): BookingWindow {
  if (session.status !== "scheduled") return "closed";
  if (
    session.booking_opens_at &&
    now < new Date(session.booking_opens_at).getTime()
  )
    return "not_yet";
  if (
    session.booking_closes_at &&
    now >= new Date(session.booking_closes_at).getTime()
  )
    return "closed";
  return "open";
}
