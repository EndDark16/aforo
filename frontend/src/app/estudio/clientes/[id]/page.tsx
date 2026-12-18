"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ShoppingBag } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";

import { ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { SellDialog } from "@/components/staff/sell-dialog";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  BOOKING_STATUS,
  capitalize,
  formatDateTime,
  formatShortDay,
} from "@/lib/format";
import { qk } from "@/lib/queries";
import type { ClientDetail, MyBooking } from "@/lib/types";

function BookingList({ items, empty }: { items: MyBooking[]; empty: string }) {
  const { timezone } = useAuth();
  if (items.length === 0)
    return <p className="text-sm text-muted-foreground">{empty}</p>;
  return (
    <ul className="space-y-2 text-sm">
      {items.map((b) => (
        <li key={b.id} className="flex items-center justify-between gap-2">
          <span>
            {b.class_name} · {capitalize(formatDateTime(b.starts_at, timezone))}
          </span>
          <Badge variant={b.status === "no_show" ? "destructive" : "secondary"}>
            {BOOKING_STATUS[b.status] ?? b.status}
          </Badge>
        </li>
      ))}
    </ul>
  );
}

export default function ClientDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { timezone } = useAuth();
  const detail = useQuery({
    queryKey: qk.client(id),
    queryFn: () => api<ClientDetail>(`/v1/clients/${id}`),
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
          <SellDialog
            client={client}
            trigger={
              <Button>
                <ShoppingBag className="size-4" aria-hidden /> Vender paquete
              </Button>
            }
          />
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
      <div className="grid gap-4 md:grid-cols-3">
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
              {credits.lots
                .filter((l) => !l.expired && l.remaining > 0)
                .map((l) => (
                  <li key={l.id}>
                    {l.remaining} vencen el{" "}
                    {formatShortDay(l.expires_at, timezone)}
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
            <p className="text-3xl font-semibold">
              {bookings.upcoming.filter((b) => b.status === "confirmed").length}
            </p>
          </CardContent>
        </Card>
      </div>
      <div className="mt-6 grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Próximas</CardTitle>
          </CardHeader>
          <CardContent>
            <BookingList
              items={bookings.upcoming}
              empty="Sin reservas próximas."
            />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Historial</CardTitle>
          </CardHeader>
          <CardContent>
            <BookingList
              items={bookings.past.slice(0, 20)}
              empty="Sin historial."
            />
          </CardContent>
        </Card>
      </div>
    </>
  );
}
