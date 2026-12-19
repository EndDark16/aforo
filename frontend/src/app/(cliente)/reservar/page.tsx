"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { SessionDialog } from "@/components/client/session-dialog";
import { PageHeader } from "@/components/states";
import { OfferBanner } from "@/components/client/offer-banner";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { WeekCalendar } from "@/components/week-calendar";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime } from "@/lib/format";
import { qk } from "@/lib/queries";
import type { ClassSession, Me, MyWaitlist } from "@/lib/types";

export default function BookPage() {
  const { timezone } = useAuth();
  const [selected, setSelected] = useState<ClassSession | null>(null);
  const me = useQuery({ queryKey: qk.me, queryFn: () => api<Me>("/v1/me") });
  const waitlist = useQuery({
    queryKey: qk.myWaitlist,
    queryFn: () => api<MyWaitlist[]>("/v1/waitlist/me"),
    refetchInterval: 30_000,
  });
  const offers = (waitlist.data ?? []).filter((w) => w.status === "offered");
  const blockedUntil =
    me.data?.blocked_until && new Date(me.data.blocked_until) > new Date()
      ? me.data.blocked_until
      : null;

  return (
    <>
      <PageHeader
        title="Reservar clase"
        description={
          me.data ? (
            <>
              Tienes{" "}
              <strong className="text-foreground">
                {me.data.credits_available}
              </strong>{" "}
              {me.data.credits_available === 1
                ? "crédito disponible"
                : "créditos disponibles"}
              .
            </>
          ) : null
        }
      />
      {blockedUntil ? (
        <Alert variant="destructive" className="mb-4">
          <AlertTitle>Reservas bloqueadas temporalmente</AlertTitle>
          <AlertDescription>
            Por inasistencias recientes no puedes reservar hasta el{" "}
            {formatDateTime(blockedUntil, timezone)}.
          </AlertDescription>
        </Alert>
      ) : null}
      <OfferBanner offers={offers} />
      <WeekCalendar onSelect={setSelected} />
      <SessionDialog session={selected} onClose={() => setSelected(null)} />
    </>
  );
}
