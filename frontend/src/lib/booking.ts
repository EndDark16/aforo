import { formatDateTime, localDateKey } from "@/lib/format";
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

/** Whether cancelling now keeps the credit (the API decides; this mirrors it for the wording). */
export function cancelsLate(
  booking: { late_cancel_from?: string | null },
  now: number,
): boolean {
  return booking.late_cancel_from
    ? now >= new Date(booking.late_cancel_from).getTime()
    : false;
}

/** "Puedes cancelar sin perder el crédito hasta jue 17 dic, 12:30 p. m." (audit I9). */
export function cancelDeadline(
  booking: { late_cancel_from?: string | null },
  timezone: string,
): string | null {
  if (!booking.late_cancel_from) return null;
  // The time already ends in "a. m." or "p. m.", so no closing period.
  return `Puedes cancelar sin perder el crédito hasta el ${formatDateTime(booking.late_cancel_from, timezone)}`;
}

/** What happened to a booking that is over, in words (audit I12). */
export function historyNote(status: string): string | null {
  switch (status) {
    case "cancelled":
      return "Cancelada a tiempo · crédito devuelto";
    case "late_cancelled":
      return "Cancelada tarde · sin devolución";
    case "cancelled_by_studio":
      return "Cancelada por el estudio · crédito devuelto";
    default:
      return null;
  }
}

export interface LotGroup {
  key: string;
  expiresAt: string;
  remaining: number;
}

/** Live credits added up per expiry day, soonest first: "8 vencen el dom 17 ene" (audit I8). */
export function groupLotsByExpiry(
  lots: { remaining: number; expired: boolean; expires_at: string }[],
  timezone: string,
): LotGroup[] {
  const groups = new Map<string, LotGroup>();
  for (const lot of lots) {
    if (lot.expired || lot.remaining <= 0) continue;
    const key = localDateKey(lot.expires_at, timezone);
    const group = groups.get(key);
    if (group) group.remaining += lot.remaining;
    else
      groups.set(key, {
        key,
        expiresAt: lot.expires_at,
        remaining: lot.remaining,
      });
  }
  return [...groups.values()].sort((a, b) => a.key.localeCompare(b.key));
}
