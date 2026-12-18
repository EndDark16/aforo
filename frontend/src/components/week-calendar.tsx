"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useMemo, useState } from "react";

import { EmptyState, ErrorState, LoadingRows } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useNow } from "@/hooks/use-now";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { bookingWindow } from "@/lib/booking";
import {
  capitalize,
  fmt,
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
    return <Badge variant="destructive">Cancelada</Badge>;
  if (session.status === "completed")
    return <Badge variant="secondary">Terminada</Badge>;
  if (!staff) {
    if (session.my_booking_status === "confirmed")
      return <Badge>Reservada</Badge>;
    if (session.my_waitlist_status === "offered")
      return <Badge className="animate-pulse">Cupo para ti</Badge>;
    if (session.my_waitlist_status === "waiting")
      return (
        <Badge variant="secondary">
          En espera #{session.my_waitlist_position}
        </Badge>
      );
    const window = bookingWindow(session, now);
    if (window === "closed") return <Badge variant="secondary">Cerrada</Badge>;
    if (window === "not_yet")
      return <Badge variant="outline">Aún no abre</Badge>;
  }
  if (session.spots_left === 0) {
    return (
      <Badge variant="outline">
        Llena
        {session.waitlist_count ? ` · ${session.waitlist_count} en espera` : ""}
      </Badge>
    );
  }
  return (
    <Badge
      variant="outline"
      className={cn(session.spots_left <= 2 && "border-primary text-primary")}
    >
      {staff
        ? `${session.booked_count}/${session.capacity}`
        : `${session.spots_left} de ${session.capacity} cupos`}
    </Badge>
  );
}

export function WeekCalendar({
  onSelect,
  staff = false,
}: {
  onSelect: (session: ClassSession) => void;
  staff?: boolean;
}) {
  const { timezone } = useAuth();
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
            {capitalize(fmt(start, timezone, "d MMM"))} –{" "}
            {fmt(new Date(end.getTime() - 1), timezone, "d MMM yyyy")}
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

      {query.isPending ? (
        <LoadingRows rows={5} />
      ) : query.isError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : (query.data ?? []).length === 0 ? (
        <EmptyState title="No hay clases programadas esta semana." />
      ) : (
        <div className="space-y-5">
          {days.map((day) => {
            const key = localDateKey(day, timezone);
            const sessions = byDay.get(key) ?? [];
            if (sessions.length === 0) return null;
            return (
              <section key={key} aria-labelledby={`day-${key}`}>
                <h2
                  id={`day-${key}`}
                  className={cn(
                    "mb-2 text-sm font-semibold",
                    key === todayKey && "text-primary",
                  )}
                >
                  {capitalize(fmt(day, timezone, "EEEE d 'de' MMMM"))}
                  {key === todayKey ? " · Hoy" : ""}
                </h2>
                <ul className="grid gap-2 sm:grid-cols-2">
                  {sessions.map((s) => {
                    const past = new Date(s.ends_at).getTime() < now;
                    return (
                      <li key={s.id}>
                        <button
                          type="button"
                          onClick={() => onSelect(s)}
                          data-testid="session-card"
                          className={cn(
                            "flex w-full items-center gap-3 rounded-xl border bg-card p-3 text-left transition-colors hover:border-primary/50 hover:bg-accent/40 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:outline-none",
                            (past || s.status === "cancelled") && "opacity-60",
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
                          <span className="min-w-0 flex-1">
                            <span className="block truncate font-medium">
                              {s.class_name}
                            </span>
                            <span className="block truncate text-xs text-muted-foreground">
                              {s.coach_name ?? "Coach por asignar"}
                            </span>
                          </span>
                          {statusBadge(s, staff, now)}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
