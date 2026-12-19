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
export const formatDay = (iso: string | Date, tz: string) =>
  fmt(iso, tz, "EEEE d 'de' MMMM");
export const formatShortDay = (iso: string | Date, tz: string) =>
  fmt(iso, tz, "EEE d MMM");
export const formatDateTime = (iso: string | Date, tz: string) =>
  `${formatShortDay(iso, tz)}, ${formatTime(iso, tz)}`;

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
