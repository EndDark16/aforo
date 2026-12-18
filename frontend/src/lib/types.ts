import type { components } from "./api-schema";

type S = components["schemas"];

export type AuthSession = S["AuthSessionOut"];
export type Me = S["MeOut"];
export type ClassSession = S["SessionOut"];
export type Booking = S["BookingOut"];
export type CancelResult = S["CancelOut"];
export type MyBooking = S["MyBookingOut"];
export type MyBookings = S["MyBookingsOut"];
export type MyWaitlist = S["MyWaitlistOut"];
export type WaitlistEntry = S["WaitlistEntryOut"];
export type Credits = S["CreditsOut"];
export type Lot = S["LotOut"];
export type LedgerEntry = S["LedgerEntryOut"];
export type Notification = S["NotificationOut"];
export type Member = S["MemberOut"];
export type ClientDetail = S["ClientDetailOut"];
export type Package = S["PackageOut"];
export type Purchase = S["PurchaseOut"];
export type PaymentMethod = S["PurchaseIn"]["method"];
export type ClassType = S["ClassTypeOut"];
export type Template = S["TemplateOut"];
export type GenerateResult = S["GenerateOut"];
export type Roster = S["RosterOut"];
export type AttendanceResult = S["AttendanceOut"];
export type SessionCancelResult = S["SessionCancelOut"];
export type Studio = S["StudioOut"];
export type Policies = S["StudioPolicies"];
export type Summary = S["SummaryOut"];
export type Occupancy = S["OccupancyOut"];
export type Revenue = S["RevenueOut"];
export type NoShows = S["NoShowsOut"];
export type ExpiringLot = S["ExpiringLot"];
export type AuditEntry = S["AuditEntryOut"];
export type CoachCreated = S["CoachCreatedOut"];
export type Role = "client" | "coach" | "owner";

export interface Page<T> {
  items: T[];
  next_cursor?: string | null;
}
