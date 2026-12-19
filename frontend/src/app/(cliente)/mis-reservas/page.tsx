"use client";

import { useQuery } from "@tanstack/react-query";

import { CancelBookingButton } from "@/components/bookings/cancel-booking";
import { MoreHistory } from "@/components/bookings/more-history";
import { StatusBadge } from "@/components/status-badge";
import { Countdown } from "@/components/client/countdown";
import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
} from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAction } from "@/hooks/use-action";
import { useNow } from "@/hooks/use-now";
import { api, newIdempotencyKey } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { cancelDeadline, cancelsLate, historyNote } from "@/lib/booking";
import { capitalize, formatDateTime } from "@/lib/format";
import { CLIENT_CHANGES, qk } from "@/lib/queries";
import type {
  Booking,
  CancelResult,
  MyBooking,
  MyBookings,
  MyWaitlist,
  WaitlistEntry,
} from "@/lib/types";

function BookingRow({
  booking,
  onCancel,
  busy,
}: {
  booking: MyBooking;
  onCancel?: () => void;
  busy?: boolean;
}) {
  const { timezone } = useAuth();
  const now = useNow(30_000);
  const note = historyNote(booking.status);
  const deadline =
    onCancel && !cancelsLate(booking, now)
      ? cancelDeadline(booking, timezone)
      : null;
  return (
    <Card data-testid="booking-row">
      <CardContent className="flex flex-wrap items-center gap-3">
        <span
          className="h-10 w-1.5 rounded-full"
          style={{ backgroundColor: booking.color }}
          aria-hidden
        />
        <div className="min-w-0 flex-1 basis-40">
          <p className="font-medium">{booking.class_name}</p>
          <p className="text-sm text-muted-foreground">
            {capitalize(formatDateTime(booking.starts_at, timezone))}
            {booking.coach_name ? ` · ${booking.coach_name}` : ""}
          </p>
          {note ? <p className="text-sm">{note}</p> : null}
          {deadline ? (
            <p className="text-xs text-muted-foreground">{deadline}</p>
          ) : null}
        </div>
        {note ? null : <StatusBadge kind="booking" status={booking.status} />}
        {onCancel ? (
          <CancelBookingButton
            booking={booking}
            busy={busy}
            onConfirm={onCancel}
          />
        ) : null}
      </CardContent>
    </Card>
  );
}

function WaitlistRow({ entry }: { entry: MyWaitlist }) {
  const { timezone } = useAuth();
  const accept = useAction({
    run: () =>
      api<Booking>(`/v1/waitlist/${entry.id}/accept`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
      }),
    success: "¡Cupo aceptado! Tu reserva está confirmada.",
    invalidate: CLIENT_CHANGES,
  });
  const decline = useAction({
    run: () =>
      api<WaitlistEntry>(`/v1/waitlist/${entry.id}/decline`, {
        method: "POST",
      }),
    success:
      entry.status === "offered"
        ? "Rechazaste el cupo. Se ofrecerá a la siguiente persona."
        : "Saliste de la lista de espera.",
    invalidate: CLIENT_CHANGES,
  });
  const busy = accept.isPending || decline.isPending;
  return (
    <Card
      className={
        entry.status === "offered"
          ? "border-amber-300 dark:border-amber-700"
          : undefined
      }
    >
      <CardContent className="flex flex-wrap items-center gap-3">
        <span
          className="h-10 w-1.5 rounded-full"
          style={{ backgroundColor: entry.color }}
          aria-hidden
        />
        <div className="min-w-0 flex-1">
          <p className="font-medium">{entry.class_name}</p>
          <p className="text-sm text-muted-foreground">
            {capitalize(formatDateTime(entry.starts_at, timezone))}
          </p>
          {entry.status === "offered" && entry.offer_expires_at ? (
            <p className="text-sm font-medium text-amber-900 dark:text-amber-200">
              Cupo ofrecido · vence en{" "}
              <Countdown until={entry.offer_expires_at} />
            </p>
          ) : (
            <p className="text-sm">Puesto {entry.queue_position} en la fila</p>
          )}
        </div>
        {entry.status === "offered" ? (
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="outline"
              onClick={() => decline.mutate()}
              disabled={busy}
            >
              Rechazar
            </Button>
            <Button size="sm" onClick={() => accept.mutate()} disabled={busy}>
              Aceptar cupo
            </Button>
          </div>
        ) : (
          <Button
            size="sm"
            variant="outline"
            onClick={() => decline.mutate()}
            disabled={busy}
          >
            Salir de la lista
          </Button>
        )}
      </CardContent>
    </Card>
  );
}

export default function MyBookingsPage() {
  const bookings = useQuery({
    queryKey: qk.myBookings,
    queryFn: () => api<MyBookings>("/v1/bookings/me"),
  });
  const waitlist = useQuery({
    queryKey: qk.myWaitlist,
    queryFn: () => api<MyWaitlist[]>("/v1/waitlist/me"),
  });
  const cancel = useAction({
    run: (id: string) =>
      api<CancelResult>(`/v1/bookings/${id}/cancel`, { method: "POST" }),
    success: (r) =>
      r.credit_refunded
        ? "Reserva cancelada. Te devolvimos el crédito."
        : "Reserva cancelada sin devolución de crédito.",
    invalidate: CLIENT_CHANGES,
  });

  if (bookings.isPending) return <LoadingRows />;
  if (bookings.isError)
    return (
      <ErrorState
        error={bookings.error}
        onRetry={() => void bookings.refetch()}
      />
    );
  // The API keeps "upcoming" to confirmed seats; the history is newest class first (I12).
  const upcoming = bookings.data.upcoming;
  const entries = waitlist.data ?? [];

  return (
    <>
      <PageHeader title="Mis reservas" />
      <Tabs defaultValue="upcoming">
        <TabsList>
          <TabsTrigger value="upcoming">
            Próximas ({upcoming.length})
          </TabsTrigger>
          <TabsTrigger value="waitlist">
            En espera ({entries.length})
          </TabsTrigger>
          <TabsTrigger value="past">Historial</TabsTrigger>
        </TabsList>
        <TabsContent value="upcoming" className="mt-4 space-y-2">
          {upcoming.length === 0 ? (
            <EmptyState
              title="No tienes reservas próximas."
              action={{ label: "Reservar una clase", href: "/reservar" }}
            />
          ) : null}
          {upcoming.map((b) => (
            <BookingRow
              key={b.id}
              booking={b}
              busy={cancel.isPending}
              onCancel={() => cancel.mutate(b.id)}
            />
          ))}
        </TabsContent>
        <TabsContent value="waitlist" className="mt-4 space-y-2">
          {entries.length === 0 ? (
            <EmptyState title="No estás en ninguna lista de espera.">
              Cuando una clase está llena, ábrela en el calendario y únete a su
              lista.
            </EmptyState>
          ) : null}
          {entries.map((e) => (
            <WaitlistRow key={e.id} entry={e} />
          ))}
        </TabsContent>
        <TabsContent value="past" className="mt-4 space-y-2">
          {bookings.data.past.map((b) => (
            <BookingRow key={b.id} booking={b} />
          ))}
          <MoreHistory
            key={bookings.data.past_next_cursor ?? "end"}
            url="/v1/bookings/me/history"
            cursor={bookings.data.past_next_cursor}
            render={(more) =>
              more.map((b) => <BookingRow key={b.id} booking={b} />)
            }
          />
          {bookings.data.past.length === 0 ? (
            <EmptyState title="Aún no tienes historial.">
              Tus clases pasadas y canceladas aparecen aquí.
            </EmptyState>
          ) : null}
        </TabsContent>
      </Tabs>
    </>
  );
}
