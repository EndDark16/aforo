import { formatInTimeZone, fromZonedTime, toZonedTime } from "date-fns-tz";
import { es } from "date-fns/locale";
import { addDays, startOfWeek } from "date-fns";

/** Colombian pesos, integers only (rule 15): 140000 → "$ 140.000". */
export function formatCOP(amount: number): string {
  const digits = Math.abs(Math.trunc(amount))
    .toString()
    .replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${amount < 0 ? "-" : ""}$ ${digits}`;
}

/** Short pesos for chart axes: "$3 M", "$1,5 M", "$800 mil", "$0" (audit I13). */
export function formatCOPShort(amount: number): string {
  const n = Math.abs(amount);
  const sign = amount < 0 ? "-" : "";
  const short = (v: number) =>
    v.toLocaleString("es-CO", { maximumFractionDigits: 1 });
  if (n >= 1_000_000) return `${sign}$${short(n / 1_000_000)} M`;
  if (n >= 1_000) return `${sign}$${short(n / 1_000)} mil`;
  return `${sign}$${n}`;
}

/** "+12 %" or "-5 %" against a previous value; null when there is nothing to compare with. */
export function percentChange(
  current: number,
  previous: number,
): string | null {
  if (previous <= 0) return null;
  const change = Math.round(((current - previous) / previous) * 100);
  return `${change > 0 ? "+" : ""}${change} %`;
}

/** Parses "$ 140.000", "140.000" or "140000" into an integer number of pesos. */
export function parseCOP(text: string): number | null {
  const digits = text.replace(/[^\d]/g, "");
  return digits ? Number.parseInt(digits, 10) : null;
}

export function fmt(
  iso: string | Date,
  timeZone: string,
  pattern: string,
): string {
  return formatInTimeZone(iso, timeZone, pattern, { locale: es });
}

export const formatTime = (iso: string | Date, tz: string) =>
  fmt(iso, tz, "h:mm a").replace("AM", "a. m.").replace("PM", "p. m.");
/** A wall-clock time from the schedule, "18:30" or "18:30:00", as "6:30 p. m." (audit I14). */
export function formatClock(hhmm: string): string {
  const [h, m] = hhmm.split(":").map(Number);
  const hour = h % 12 === 0 ? 12 : h % 12;
  return `${hour}:${String(m).padStart(2, "0")} ${h < 12 ? "a. m." : "p. m."}`;
}

export const formatDay = (iso: string | Date, tz: string) =>
  fmt(iso, tz, "EEEE d 'de' MMMM");
export const formatShortDay = (iso: string | Date, tz: string) =>
  fmt(iso, tz, "EEE d MMM");
export const formatDateTime = (iso: string | Date, tz: string) =>
  `${formatShortDay(iso, tz)}, ${formatTime(iso, tz)}`;
/** The same moment inside a sentence: "sáb 19 dic a las 6:00 a. m." (audit P3). */
export const formatAt = (iso: string | Date, tz: string) =>
  `${formatShortDay(iso, tz)} a las ${formatTime(iso, tz)}`;
/** A week's range for the calendar header: "14 dic – 20 dic 2026". */
export function formatRange(start: Date, end: Date, tz: string): string {
  return `${fmt(start, tz, "d MMM")} – ${fmt(end, tz, "d MMM yyyy")}`;
}
/** An hour of the day for the occupancy table: "6 a. m.", "12 p. m.". */
export function formatHour(hour: number): string {
  return `${hour % 12 === 0 ? 12 : hour % 12} ${hour < 12 ? "a. m." : "p. m."}`;
}

/** Monday 00:00 (studio time) of the week that contains `at`, returned as a UTC instant. */
export function weekStart(at: Date, timeZone: string): Date {
  const zoned = toZonedTime(at, timeZone);
  const monday = startOfWeek(zoned, { weekStartsOn: 1 });
  monday.setHours(0, 0, 0, 0);
  return fromZonedTime(monday, timeZone);
}

/** Local midnight (studio time) of the day that contains `at`, returned as a UTC instant. */
export function dayStart(at: Date, timeZone: string): Date {
  const zoned = toZonedTime(at, timeZone);
  zoned.setHours(0, 0, 0, 0);
  return fromZonedTime(zoned, timeZone);
}

/** The seven local days of a week as UTC instants of their local midnight. */
export function weekDays(start: Date, timeZone: string): Date[] {
  const zoned = toZonedTime(start, timeZone);
  return Array.from({ length: 7 }, (_, i) =>
    fromZonedTime(addDays(zoned, i), timeZone),
  );
}

export function localDateKey(iso: string | Date, timeZone: string): string {
  return fmt(iso, timeZone, "yyyy-MM-dd");
}

export function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function minutesUntil(iso: string, now: Date = new Date()): number {
  return Math.max(
    0,
    Math.round((new Date(iso).getTime() - now.getTime()) / 60000),
  );
}

export const LEDGER_REASON: Record<string, string> = {
  purchase: "Compra",
  booking: "Reserva",
  refund: "Devolución",
  refund_skipped_expired: "Sin devolución (paquete vencido)",
  studio_cancel_refund: "Devolución por cancelación del estudio",
  expire: "Vencimiento",
  no_show: "Inasistencia",
  adjustment: "Ajuste",
};

export const PAYMENT_METHOD: Record<string, string> = {
  cash: "Efectivo",
  transfer: "Transferencia",
  nequi: "Nequi",
  other: "Otro",
};

export const WEEKDAYS = [
  "Lunes",
  "Martes",
  "Miércoles",
  "Jueves",
  "Viernes",
  "Sábado",
  "Domingo",
];

/**
 * A Colombian mobile number grouped the way people read it aloud, "310 000 0016", and the
 * `tel:` link that dials it (audit I6). Anything else is shown as typed.
 */
export function formatPhone(phone: string): { label: string; href: string } {
  let digits = phone.replace(/\D/g, "");
  if (digits.length === 12 && digits.startsWith("57")) digits = digits.slice(2);
  if (digits.length === 10)
    return {
      label: `${digits.slice(0, 3)} ${digits.slice(3, 6)} ${digits.slice(6)}`,
      href: `tel:+57${digits}`,
    };
  return { label: phone.trim(), href: `tel:${phone.replace(/[^\d+]/g, "")}` };
}
