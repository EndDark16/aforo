"use client";

import { Countdown } from "@/components/client/countdown";
import { Button } from "@/components/ui/button";
import { useAction } from "@/hooks/use-action";
import { api, newIdempotencyKey } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { capitalize, formatDateTime } from "@/lib/format";
import { CLIENT_CHANGES } from "@/lib/queries";
import type { Booking, MyWaitlist, WaitlistEntry } from "@/lib/types";

/**
 * A seat offered from the waitlist stays pinned above the calendar with its countdown and both
 * answers, so it cannot scroll out of sight while it runs out (audit I10).
 */
export function OfferBanner({ offers }: { offers: MyWaitlist[] }) {
  if (offers.length === 0) return null;
  return (
    <section
      aria-label="Cupos ofrecidos"
      className="sticky top-16 z-20 mb-4 space-y-2"
    >
      {offers.map((offer) => (
        <Offer key={offer.id} offer={offer} />
      ))}
    </section>
  );
}

function Offer({ offer }: { offer: MyWaitlist }) {
  const { timezone } = useAuth();
  const accept = useAction({
    run: () =>
      api<Booking>(`/v1/waitlist/${offer.id}/accept`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
      }),
    success: "¡Cupo aceptado! Tu reserva está confirmada.",
    invalidate: CLIENT_CHANGES,
  });
  const decline = useAction({
    run: () =>
      api<WaitlistEntry>(`/v1/waitlist/${offer.id}/decline`, {
        method: "POST",
      }),
    success: "Rechazaste el cupo. Se ofrecerá a la siguiente persona.",
    invalidate: CLIENT_CHANGES,
  });
  const busy = accept.isPending || decline.isPending;
  return (
    <div
      role="status"
      className="flex flex-col gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-amber-950 shadow-md sm:flex-row sm:items-center dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100"
    >
      <div className="min-w-0 flex-1">
        <p className="font-semibold">¡Se liberó un cupo para ti!</p>
        <p className="text-sm">
          {offer.class_name} ·{" "}
          {capitalize(formatDateTime(offer.starts_at, timezone))}
        </p>
        {offer.offer_expires_at ? (
          <p className="text-sm font-medium">
            Vence en <Countdown until={offer.offer_expires_at} />
          </p>
        ) : null}
      </div>
      <div className="grid grid-cols-2 gap-2 sm:flex">
        <Button
          variant="outline"
          className="bg-transparent"
          disabled={busy}
          onClick={() => decline.mutate()}
        >
          Rechazar
        </Button>
        <Button disabled={busy} onClick={() => accept.mutate()}>
          {accept.isPending ? "Aceptando…" : "Aceptar cupo"}
        </Button>
      </div>
    </div>
  );
}
