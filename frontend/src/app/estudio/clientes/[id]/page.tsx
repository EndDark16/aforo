"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ShoppingBag } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";

import { StatusBadge } from "@/components/status-badge";
import { ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { ResetPasswordDialog } from "@/components/staff/reset-password-dialog";
import { SellDialog } from "@/components/staff/sell-dialog";
import { CancelBookingButton } from "@/components/bookings/cancel-booking";
import { MoreHistory } from "@/components/bookings/more-history";
import { useAction } from "@/hooks/use-action";
import { groupLotsByExpiry, historyNote } from "@/lib/booking";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { capitalize, formatDateTime, formatShortDay } from "@/lib/format";
import { qk } from "@/lib/queries";
import type { CancelResult, ClientDetail, MyBooking } from "@/lib/types";

function BookingList({
  items,
  empty,
  clientName,
  onCancel,
  busy,
}: {
  items: MyBooking[];
  empty?: string;
  clientName?: string;
  onCancel?: (booking: MyBooking) => void;
  busy?: boolean;
}) {
  const { timezone } = useAuth();
  if (items.length === 0)
    return empty ? (
      <p className="text-sm text-muted-foreground">{empty}</p>
    ) : null;
  return (
    <ul className="divide-y text-sm" data-testid="client-bookings">
      {items.map((b) => (
        <li
          key={b.id}
          className="flex flex-wrap items-center justify-between gap-2 py-2"
        >
          <span className="min-w-0">
            <span className="block font-medium">{b.class_name}</span>
            <span className="block text-muted-foreground">
              {capitalize(formatDateTime(b.starts_at, timezone))}
              {historyNote(b.status) ? ` · ${historyNote(b.status)}` : ""}
            </span>
          </span>
          {onCancel ? (
            <CancelBookingButton
              booking={b}
              clientName={clientName}
              busy={busy}
              onConfirm={() => onCancel(b)}
            />
          ) : (
            <StatusBadge kind="booking" status={b.status} />
          )}
        </li>
      ))}
    </ul>
  );
}

export default function ClientDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { timezone, role, me } = useAuth();
  const detail = useQuery({
    queryKey: qk.client(id),
    queryFn: () => api<ClientDetail>(`/v1/clients/${id}`),
  });
  const cancel = useAction({
    run: (bookingId: string) =>
      api<CancelResult>(`/v1/bookings/${bookingId}/cancel`, {
        method: "POST",
      }),
    success: (r) =>
      r.credit_refunded
        ? "Reserva cancelada. El crédito volvió al cliente."
        : "Reserva cancelada sin devolución del crédito.",
    invalidate: [qk.client(id), qk.clients, qk.sessions],
  });

  if (detail.isPending) return <LoadingRows />;
  if (detail.isError)
    return (
      <ErrorState error={detail.error} onRetry={() => void detail.refetch()} />
    );
  const { client, credits, bookings, no_shows_in_window } = detail.data;
  const blocked =
    client.blocked_until && new Date(client.blocked_until) > new Date();

  return (
    <>
      <Button variant="ghost" size="sm" asChild className="mb-2">
        <Link href="/estudio/clientes">
          <ArrowLeft className="size-4" aria-hidden />
          Clientes
        </Link>
      </Button>
      <PageHeader
        title={client.full_name}
        description={`${client.email}${client.phone ? ` · ${client.phone}` : ""} · cliente desde ${formatShortDay(client.created_at, timezone)}`}
        actions={
          <div className="flex flex-wrap gap-2">
            {/* Demo passwords are public, so there is nothing to reset there. */}
            {role === "owner" && !me?.is_demo && !client.is_demo ? (
              <ResetPasswordDialog
                userId={client.user_id}
                name={client.full_name}
              />
            ) : null}
            <SellDialog
              client={client}
              trigger={
                <Button>
                  <ShoppingBag className="size-4" aria-hidden /> Vender paquete
                </Button>
              }
            />
          </div>
        }
      />
      {blocked && client.blocked_until ? (
        <Alert variant="destructive" className="mb-4">
          <AlertDescription>
            Bloqueado por inasistencias hasta el{" "}
            {formatDateTime(client.blocked_until, timezone)}.
          </AlertDescription>
        </Alert>
      ) : null}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Créditos disponibles
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-3xl font-semibold" data-testid="client-credits">
              {credits.available}
            </p>
            <ul className="mt-3 space-y-1 text-sm text-muted-foreground">
              {groupLotsByExpiry(credits.lots, timezone).map((g) => (
                <li key={g.key}>
                  {g.remaining} {g.remaining === 1 ? "vence" : "vencen"} el{" "}
                  {formatShortDay(g.expiresAt, timezone)}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Inasistencias recientes
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-3xl font-semibold">{no_shows_in_window}</p>
            <p className="mt-1 text-sm text-muted-foreground">
              En la ventana configurada del estudio.
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Próximas reservas
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-3xl font-semibold">{bookings.upcoming.length}</p>
          </CardContent>
        </Card>
      </div>
      <div className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Próximas</CardTitle>
          </CardHeader>
          <CardContent>
            <BookingList
              items={bookings.upcoming}
              empty="Sin reservas próximas."
              clientName={client.full_name}
              busy={cancel.isPending}
              onCancel={(b) => cancel.mutate(b.id)}
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Historial</CardTitle>
          </CardHeader>
          <CardContent>
            <BookingList items={bookings.past} empty="Sin historial." />
            <MoreHistory
              key={bookings.past_next_cursor ?? "end"}
              url={`/v1/clients/${id}/bookings/history`}
              cursor={bookings.past_next_cursor}
              render={(more) => <BookingList items={more} />}
            />
          </CardContent>
        </Card>
      </div>
    </>
  );
}
