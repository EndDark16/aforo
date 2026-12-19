"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useMemo } from "react";

import { StatusBadge } from "@/components/status-badge";
import { LoadingRows } from "@/components/states";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useNow } from "@/hooks/use-now";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dayStart, formatTime, localDateKey } from "@/lib/format";
import { qk } from "@/lib/queries";
import type { ClassSession } from "@/lib/types";
import { cn } from "@/lib/utils";

const DAY_MS = 24 * 60 * 60 * 1000;

/** Today's and tomorrow's classes, the coach's own first: the screen a coach opens at the front desk. */
export function UpcomingClasses() {
  const { timezone, session } = useAuth();
  const now = useNow(60_000);
  const todayKey = localDateKey(new Date(now), timezone);
  // Keyed by the local date so the query only changes when the day does, not on every tick.
  const start = useMemo(
    () => dayStart(new Date(`${todayKey}T12:00:00Z`), timezone),
    [todayKey, timezone],
  );
  const end = new Date(start.getTime() + 2 * DAY_MS);

  const query = useQuery({
    queryKey: [...qk.sessions, "upcoming", start.toISOString()],
    queryFn: () =>
      api<ClassSession[]>("/v1/sessions", {
        query: { from: start.toISOString(), to: end.toISOString() },
      }),
    refetchInterval: 60_000,
  });

  const days = [
    { key: todayKey, label: "Hoy" },
    {
      key: localDateKey(new Date(end.getTime() - DAY_MS), timezone),
      label: "Mañana",
    },
  ];
  const mine = (s: ClassSession) =>
    s.coach_id !== null && s.coach_id === session?.user.id;

  return (
    <div className="mb-8 grid grid-cols-1 gap-4 md:grid-cols-2">
      {days.map(({ key, label }) => {
        const sessions = (query.data ?? [])
          .filter((s) => localDateKey(s.starts_at, timezone) === key)
          .sort(
            (a, b) =>
              Number(mine(b)) - Number(mine(a)) ||
              a.starts_at.localeCompare(b.starts_at),
          );
        return (
          <Card key={key}>
            <CardHeader>
              <CardTitle>{label}</CardTitle>
            </CardHeader>
            <CardContent>
              {query.isPending ? (
                <LoadingRows rows={2} />
              ) : sessions.length === 0 ? (
                <p className="text-sm text-muted-foreground">Sin clases.</p>
              ) : (
                <ul className="space-y-1">
                  {sessions.map((s) => (
                    <li key={s.id}>
                      <Link
                        href={`/estudio/clases/${s.id}`}
                        className={cn(
                          "flex items-center gap-3 rounded-lg px-2 py-2 text-sm hover:bg-accent",
                          s.status === "cancelled" && "opacity-60",
                        )}
                      >
                        <span className="w-20 font-medium whitespace-nowrap tabular-nums">
                          {formatTime(s.starts_at, timezone)}
                        </span>
                        <span className="min-w-0 flex-1 truncate">
                          {s.class_name}
                          <span className="text-muted-foreground">
                            {" "}
                            · {s.coach_name ?? "sin coach"}
                          </span>
                        </span>
                        {mine(s) ? (
                          <StatusBadge tone="info">Tu clase</StatusBadge>
                        ) : null}
                        <span className="tabular-nums text-muted-foreground">
                          {s.status === "cancelled"
                            ? "Cancelada"
                            : `${s.booked_count}/${s.capacity}`}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}
