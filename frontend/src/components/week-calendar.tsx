"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useMemo, useState } from "react";

import { StatusBadge } from "@/components/status-badge";
import { EmptyState, ErrorState, LoadingRows } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useMediaQuery } from "@/hooks/use-media-query";
import { useNow } from "@/hooks/use-now";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { bookingWindow } from "@/lib/booking";
import { WEEKDAY_LETTERS, splitDay } from "@/lib/calendar";
import {
  capitalize,
  fmt,
  formatDay,
  formatRange,
  formatTime,
  localDateKey,
  weekDays,
  weekStart,
} from "@/lib/format";
import { qk } from "@/lib/queries";
import type { ClassSession } from "@/lib/types";
import { cn } from "@/lib/utils";

const WEEK_MS = 7 * 24 * 60 * 60 * 1000;

function statusBadge(session: ClassSession, staff: boolean, now: number) {
  if (session.status === "cancelled")
    return <StatusBadge kind="session" status="cancelled" />;
  if (session.status === "completed")
    return <StatusBadge kind="session" status="completed" />;
  if (!staff) {
    if (session.my_booking_status === "confirmed")
      return <StatusBadge kind="session" status="booked" />;
    if (session.my_waitlist_status === "offered")
      return (
        <StatusBadge
          kind="waitlist"
          status="offered"
          className="motion-safe:animate-pulse"
        />
      );
    if (session.my_waitlist_status === "waiting")
      return (
        <StatusBadge kind="waitlist" status="waiting">
          En espera #{session.my_waitlist_position}
        </StatusBadge>
      );
    const window = bookingWindow(session, now);
    if (window === "closed")
      return <StatusBadge kind="session" status="closed" />;
    if (window === "not_yet")
      return <StatusBadge kind="session" status="not_yet" />;
  }
  if (session.spots_left === 0) {
    return (
      <StatusBadge kind="session" status="full">
        Llena
        {session.waitlist_count ? ` · ${session.waitlist_count} en espera` : ""}
      </StatusBadge>
    );
  }
  const label = staff
    ? `${session.booked_count}/${session.capacity}`
    : `${session.spots_left} ${session.spots_left === 1 ? "libre" : "libres"}`; // audit P2
  // A count, not a state: plain outline, amber when only a couple of spots are left.
  return session.spots_left <= 2 ? (
    <StatusBadge tone="warning">{label}</StatusBadge>
  ) : (
    <Badge variant="outline">{label}</Badge>
  );
}

export function WeekCalendar({
  onSelect,
  staff = false,
}: {
  onSelect: (session: ClassSession) => void;
  staff?: boolean;
}) {
  const { timezone, role } = useAuth();
  const [offset, setOffset] = useState(0);
  const start = useMemo(
    () =>
      new Date(weekStart(new Date(), timezone).getTime() + offset * WEEK_MS),
    [offset, timezone],
  );
  const end = useMemo(() => new Date(start.getTime() + WEEK_MS), [start]);
  const days = useMemo(() => weekDays(start, timezone), [start, timezone]);

  const query = useQuery({
    queryKey: [...qk.sessions, start.toISOString()],
    queryFn: () =>
      api<ClassSession[]>("/v1/sessions", {
        query: { from: start.toISOString(), to: end.toISOString() },
      }),
    refetchInterval: 60_000,
  });

  const byDay = useMemo(() => {
    const map = new Map<string, ClassSession[]>();
    for (const s of query.data ?? []) {
      const key = localDateKey(s.starts_at, timezone);
      map.set(key, [...(map.get(key) ?? []), s]);
    }
    return map;
  }, [query.data, timezone]);
  const now = useNow();
  const todayKey = localDateKey(new Date(now), timezone);
  const phone = useMediaQuery("(max-width: 639px)");
  const keys = days.map((d) => localDateKey(d, timezone));
  const [picked, setPicked] = useState<{ offset: number; key: string } | null>(
    null,
  );
  // Phones show one day at a time: today by default, else the first day with classes.
  const selectedKey =
    picked?.offset === offset
      ? picked.key
      : keys.includes(todayKey)
        ? todayKey
        : (keys.find((k) => byDay.has(k)) ?? keys[0]);
  const visibleDays = days.filter((_, i) => {
    const key = keys[i];
    if (staff) return true;
    if (phone) return key === selectedKey;
    return key >= todayKey; // on a computer the client's week starts today
  });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <Button
          variant="outline"
          size="icon"
          aria-label="Semana anterior"
          onClick={() => setOffset((o) => o - 1)}
          disabled={!staff && offset <= 0}
        >
          <ChevronLeft />
        </Button>
        <div className="text-center">
          <p className="font-medium">
            {capitalize(
              formatRange(start, new Date(end.getTime() - 1), timezone),
            )}
          </p>
          {offset !== 0 ? (
            <button
              className="text-xs text-primary hover:underline"
              onClick={() => setOffset(0)}
            >
              Volver a esta semana
            </button>
          ) : (
            <p className="text-xs text-muted-foreground">Esta semana</p>
          )}
        </div>
        <Button
          variant="outline"
          size="icon"
          aria-label="Semana siguiente"
          onClick={() => setOffset((o) => o + 1)}
        >
          <ChevronRight />
        </Button>
      </div>

      {!staff && phone ? (
        <div
          className="grid grid-cols-7 gap-1"
          role="group"
          aria-label="Días de la semana"
        >
          {days.map((day, i) => {
            const key = keys[i];
            const selected = key === selectedKey;
            const isToday = key === todayKey;
            return (
              <button
                key={key}
                type="button"
                aria-pressed={selected}
                onClick={() => setPicked({ offset, key })}
                className={cn(
                  "flex flex-col items-center rounded-lg py-1.5 text-xs transition-colors focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none",
                  selected
                    ? "bg-foreground text-background"
                    : "hover:bg-accent",
                  key < todayKey && !selected && "text-muted-foreground",
                )}
              >
                {/* Visible letters and number, with the full day for screen readers. */}
                <span aria-hidden>{WEEKDAY_LETTERS[i]}</span>
                <span className="sr-only">
                  {capitalize(formatDay(day, timezone))}
                  {isToday ? ", hoy" : ""}
                </span>
                <span
                  aria-hidden
                  className={cn(
                    "text-base font-semibold tabular-nums",
                    isToday && !selected && "underline underline-offset-4",
                  )}
                >
                  {fmt(day, timezone, "d")}
                </span>
              </button>
            );
          })}
        </div>
      ) : null}

      {query.isPending ? (
        <LoadingRows rows={5} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : (query.data ?? []).length === 0 ? (
        <EmptyState
          title="No hay clases programadas esta semana."
          action={
            role === "owner"
              ? { label: "Ir al horario", href: "/estudio/horario" }
              : undefined
          }
        >
          {staff
            ? role === "owner"
              ? "Publica las clases desde el horario semanal."
              : "La dueña del estudio publica las clases desde el horario."
            : "Mira la semana siguiente con la flecha de arriba."}
        </EmptyState>
      ) : (
        <div className="space-y-5">
          {visibleDays.map((day) => {
            const key = localDateKey(day, timezone);
            const sessions = byDay.get(key) ?? [];
            if (sessions.length === 0) {
              return phone && !staff ? (
                <p key={key} className="text-sm text-muted-foreground">
                  No hay clases este día.
                </p>
              ) : null;
            }
            return (
              <section key={key} aria-labelledby={`day-${key}`}>
                <h2
                  id={`day-${key}`}
                  className={cn(
                    "mb-2 text-sm font-semibold",
                    key === todayKey && "text-primary",
                  )}
                >
                  {capitalize(formatDay(day, timezone))}
                  {key === todayKey ? " · Hoy" : ""}
                </h2>
                <DayClasses
                  sessions={sessions}
                  today={key === todayKey && !staff}
                  staff={staff}
                  now={now}
                  timezone={timezone}
                  onSelect={onSelect}
                />
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}

function SessionCard({
  session: s,
  staff,
  now,
  timezone,
  dimmed,
  onSelect,
}: {
  session: ClassSession;
  staff: boolean;
  now: number;
  timezone: string;
  dimmed: boolean;
  onSelect: (session: ClassSession) => void;
}) {
  return (
    <li>
      <button
        type="button"
        onClick={() => onSelect(s)}
        data-testid="session-card"
        className={cn(
          "flex w-full items-center gap-3 rounded-xl border bg-card p-3 text-left transition-colors hover:border-primary/50 hover:bg-accent/40 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none",
          dimmed && "bg-muted/50 text-muted-foreground",
        )}
      >
        <span
          className="h-10 w-1.5 shrink-0 rounded-full"
          style={{ backgroundColor: s.color }}
          aria-hidden
        />
        <span className="w-20 shrink-0 text-sm font-semibold whitespace-nowrap tabular-nums">
          {formatTime(s.starts_at, timezone)}
        </span>
        <span className="min-w-0 flex-1 break-words">
          <span className="block font-medium">{s.class_name}</span>
          <span className="block text-xs text-muted-foreground">
            {s.coach_name ?? "Coach por asignar"}
          </span>
        </span>
        {statusBadge(s, staff, now)}
      </button>
    </li>
  );
}

/**
 * The classes of one day. For a client's today, the classes still ahead come first and the ones
 * already over (or closed) wait behind "Ver clases anteriores", dimmed.
 */
function DayClasses({
  sessions,
  today,
  staff,
  now,
  timezone,
  onSelect,
}: {
  sessions: ClassSession[];
  today: boolean;
  staff: boolean;
  now: number;
  timezone: string;
  onSelect: (session: ClassSession) => void;
}) {
  const [showEarlier, setShowEarlier] = useState(false);
  const card = (s: ClassSession, dimmed: boolean) => (
    <SessionCard
      key={s.id}
      session={s}
      staff={staff}
      now={now}
      timezone={timezone}
      dimmed={dimmed}
      onSelect={onSelect}
    />
  );
  const isOver = (s: ClassSession) =>
    new Date(s.ends_at).getTime() < now || s.status === "cancelled";
  if (!today) {
    return (
      <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {sessions.map((s) => card(s, isOver(s)))}
      </ul>
    );
  }
  const { ahead, earlier } = splitDay(sessions, now);
  return (
    <div className="space-y-2">
      {ahead.length > 0 ? (
        <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {ahead.map((s) => card(s, false))}
        </ul>
      ) : (
        <p className="text-sm text-muted-foreground">
          No quedan clases por reservar hoy.
        </p>
      )}
      {earlier.length > 0 ? (
        <>
          <button
            type="button"
            className="text-sm text-muted-foreground underline-offset-4 hover:underline"
            aria-expanded={showEarlier}
            onClick={() => setShowEarlier((v) => !v)}
          >
            {showEarlier
              ? "Ocultar clases anteriores"
              : `Ver clases anteriores (${earlier.length})`}
          </button>
          {showEarlier ? (
            <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {earlier.map((s) => card(s, true))}
            </ul>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
