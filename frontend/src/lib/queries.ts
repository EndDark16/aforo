/** Query keys shared by pages so mutations can refresh exactly what they change. */
export const qk = {
  me: ["me"] as const,
  sessions: ["sessions"] as const,
  session: (id: string) => ["sessions", "detail", id] as const,
  roster: (id: string) => ["sessions", "roster", id] as const,
  myBookings: ["my-bookings"] as const,
  myWaitlist: ["my-waitlist"] as const,
  credits: ["credits"] as const,
  ledger: ["ledger"] as const,
  inbox: ["inbox"] as const,
  unread: ["inbox", "unread"] as const,
  clients: ["clients"] as const,
  client: (id: string) => ["clients", id] as const,
  purchases: ["purchases"] as const,
  packages: ["packages"] as const,
  classTypes: ["class-types"] as const,
  templates: ["templates"] as const,
  coaches: ["coaches"] as const,
  studio: ["studio"] as const,
  reports: ["reports"] as const,
  audit: ["audit"] as const,
};

export const CLIENT_CHANGES = [
  qk.sessions,
  qk.myBookings,
  qk.myWaitlist,
  qk.credits,
  qk.ledger,
  qk.me,
  qk.inbox,
];
