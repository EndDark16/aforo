"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Clock, MapPin, UserRound, Users } from "lucide-react";
import { useMemo } from "react";

import { StatusBadge } from "@/components/status-badge";
import { CancelBookingButton } from "@/components/bookings/cancel-booking";
import { Countdown } from "@/components/client/countdown";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useAction } from "@/hooks/use-action";
import { useNow } from "@/hooks/use-now";
import { ApiError, api, newIdempotencyKey } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { bookingWindow, cancelDeadline } from "@/lib/booking";
import { capitalize, formatDay, formatTime } from "@/lib/format";
import { CLIENT_CHANGES, qk } from "@/lib/queries";
import type {
  Booking,
  CancelResult,
  ClassSession,
  Me,
  MyBookings,
  WaitlistEntry,
} from "@/lib/types";

interface Props {
  session: ClassSession | null;
  onClose: () => void;
}

export function SessionDialog({ session, onClose }: Props) {
  const { timezone, me } = useAuth();
  const now = useNow(15_000);
  // One key per opened dialog: double clicks and retries of the same intent never book twice.
  const bookKey = useMemo(
    () => (session ? newIdempotencyKey() : ""),
    [session],
  );
  const acceptKey = useMemo(
    () => (session ? newIdempotencyKey() : ""),
    [session],
  );
  const myBookings = useQuery({
    queryKey: qk.myBookings,
    queryFn: () => api<MyBookings>("/v1/bookings/me"),
    enabled: Boolean(session?.my_booking_id),
  });

  const queryClient = useQueryClient();
  // The key travels with each call: the optimistic update closes the dialog (and renews the memo)
  // before the request is sent.
  const book = useAction({
    run: ({ id, key }: { id: string; key: string }) =>
      api<Booking>("/v1/bookings", {
        method: "POST",
        body: { session_id: id },
        idempotencyKey: key,
      }),
    success: (b) =>
      `¡Reserva confirmada! Te quedan ${b.credits_available ?? 0} créditos.`,
    invalidate: CLIENT_CHANGES,
    // Show the seat as taken right away; the rollback restores the calendar and the balance if the API says no.
    optimistic: ({ id }) => {
      const calendars = queryClient.getQueriesData<ClassSession[]>({
        queryKey: qk.sessions,
      });
      const me = queryClient.getQueryData<Me>(qk.me);
      queryClient.setQueriesData<ClassSession[]>(
        { queryKey: qk.sessions },
        (old) =>
          Array.isArray(old)
            ? old.map((s) =>
                s.id === id
                  ? {
                      ...s,
                      my_booking_status: "confirmed",
                      spots_left: Math.max(0, s.spots_left - 1),
                      booked_count: s.booked_count + 1,
                    }
                  : s,
              )
            : old,
      );
      if (me)
        queryClient.setQueryData<Me>(qk.me, {
          ...me,
          credits_available: Math.max(0, me.credits_available - 1),
        });
      onClose();
      return () => {
        calendars.forEach(([key, data]) => queryClient.setQueryData(key, data));
        if (me) queryClient.setQueryData(qk.me, me);
      };
    },
    errorToast: (error, { id }) =>
      error instanceof ApiError && error.code === "SESSION_FULL"
        ? {
            message: "La clase se llenó. ¿Quieres entrar a la lista de espera?",
            action: { label: "Unirme", onClick: () => join.mutate(id) },
          }
        : undefined,
  });
  const cancel = useAction({
    run: (bookingId: string) =>
      api<CancelResult>(`/v1/bookings/${bookingId}/cancel`, { method: "POST" }),
    success: (r) =>
      r.credit_refunded
        ? "Reserva cancelada. Te devolvimos el crédito."
        : "Reserva cancelada sin devolución de crédito.",
    invalidate: CLIENT_CHANGES,
    onSuccess: onClose,
  });
  const join = useAction({
    run: (id: string) =>
      api<WaitlistEntry>(`/v1/sessions/${id}/waitlist`, { method: "POST" }),
    success: (e) =>
      `Estás en la lista de espera, puesto ${e.queue_position ?? e.position}.`,
    invalidate: CLIENT_CHANGES,
    onSuccess: onClose,
  });
  const leave = useAction({
    run: (id: string) =>
      api<WaitlistEntry>(`/v1/sessions/${id}/waitlist`, { method: "DELETE" }),
    success: "Saliste de la lista de espera.",
    invalidate: CLIENT_CHANGES,
    onSuccess: onClose,
  });
  const accept = useAction({
    run: (entryId: string) =>
      api<Booking>(`/v1/waitlist/${entryId}/accept`, {
        method: "POST",
        idempotencyKey: acceptKey,
      }),
    success: "¡Cupo aceptado! Tu reserva está confirmada.",
    invalidate: CLIENT_CHANGES,
    onSuccess: onClose,
  });
  const decline = useAction({
    run: (entryId: string) =>
      api<WaitlistEntry>(`/v1/waitlist/${entryId}/decline`, { method: "POST" }),
    success: "Rechazaste el cupo. Se ofrecerá a la siguiente persona.",
    invalidate: CLIENT_CHANGES,
    onSuccess: onClose,
  });

  const cutoffHours = me?.cancel_cutoff_hours ?? 6;
  const offerMinutes = me?.offer_ttl_minutes ?? 30;

  if (!session) return null;
  const busy = [book, cancel, join, leave, accept, decline].some(
    (m) => m.isPending,
  );
  const booking = myBookings.data?.upcoming.find(
    (b) => b.id === session.my_booking_id,
  );
  const lateFrom = booking?.late_cancel_from
    ? new Date(booking.late_cancel_from)
    : null;
  const isLate = lateFrom !== null && now >= lateFrom.getTime();
  const offered =
    session.my_waitlist_status === "offered" && session.my_offer_expires_at;
  const waiting = session.my_waitlist_status === "waiting";
  const confirmed = session.my_booking_status === "confirmed";
  const cancelled = session.status === "cancelled";
  const window = bookingWindow(session, now);

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <span
              className="size-3 rounded-full"
              style={{ backgroundColor: session.color }}
              aria-hidden
            />
            {session.class_name}
          </DialogTitle>
          <DialogDescription>
            {capitalize(formatDay(session.starts_at, timezone))}
          </DialogDescription>
        </DialogHeader>
        <dl className="grid gap-2 text-sm">
          <div className="flex items-center gap-2">
            <Clock className="size-4 text-muted-foreground" aria-hidden />
            <dt className="sr-only">Hora</dt>
            <dd>
              {formatTime(session.starts_at, timezone)} –{" "}
              {formatTime(session.ends_at, timezone)}
            </dd>
          </div>
          {session.coach_name ? (
            <div className="flex items-center gap-2">
              <UserRound className="size-4 text-muted-foreground" aria-hidden />
              <dt className="sr-only">Coach</dt>
              <dd>Con {session.coach_name}</dd>
            </div>
          ) : null}
          <div className="flex items-center gap-2">
            <Users className="size-4 text-muted-foreground" aria-hidden />
            <dt className="sr-only">Cupos</dt>
            <dd>
              {session.spots_left > 0
                ? `${session.spots_left} de ${session.capacity} cupos libres`
                : "Clase llena"}
              {session.waitlist_count
                ? ` · ${session.waitlist_count} en espera`
                : ""}
            </dd>
          </div>
          <div className="flex items-center gap-2">
            <MapPin className="size-4 text-muted-foreground" aria-hidden />
            <dt className="sr-only">Estado</dt>
            <dd className="flex flex-wrap gap-1">
              {cancelled ? (
                <StatusBadge kind="booking" status="cancelled_by_studio" />
              ) : null}
              {confirmed ? (
                <StatusBadge kind="session" status="booked">
                  Tienes reserva
                </StatusBadge>
              ) : null}
              {waiting ? (
                <StatusBadge kind="waitlist" status="waiting">
                  En espera · puesto {session.my_waitlist_position}
                </StatusBadge>
              ) : null}
              {offered ? (
                <StatusBadge kind="waitlist" status="offered">
                  ¡Tienes un cupo ofrecido!
                </StatusBadge>
              ) : null}
              {!cancelled && !confirmed && !waiting && !offered ? (
                <span className="text-muted-foreground">Sin reserva</span>
              ) : null}
            </dd>
          </div>
        </dl>

        {offered && session.my_offer_expires_at ? (
          <p className="rounded-lg bg-accent p-3 text-sm">
            Se liberó un cupo para ti. Acéptalo antes de que venza:{" "}
            <Countdown until={session.my_offer_expires_at} />
          </p>
        ) : null}
        {!confirmed &&
        !offered &&
        !waiting &&
        !cancelled &&
        window !== "open" ? (
          <p className="rounded-lg bg-muted p-3 text-sm text-muted-foreground">
            {window === "not_yet" && session.booking_opens_at
              ? `Las reservas abren el ${formatDay(session.booking_opens_at, timezone)} a las ${formatTime(session.booking_opens_at, timezone)}.`
              : "Las reservas para esta clase ya cerraron."}
          </p>
        ) : null}
        {confirmed && lateFrom ? (
          <p
            className={
              isLate
                ? "rounded-lg bg-destructive/10 p-3 text-sm text-destructive"
                : "text-sm text-muted-foreground"
            }
          >
            {isLate
              ? "Ya pasó el límite de cancelación: si cancelas, no se devuelve el crédito."
              : cancelDeadline(booking ?? {}, timezone)}
          </p>
        ) : null}

        {!cancelled && !confirmed && !offered && window === "open" ? (
          <p className="text-sm text-muted-foreground">
            {session.spots_left > 0
              ? `Puedes cancelar sin perder el crédito hasta ${cutoffHours} ${cutoffHours === 1 ? "hora" : "horas"} antes de la clase.`
              : `Si se libera un cupo te avisamos y tendrás ${offerMinutes} minutos para aceptarlo.`}
          </p>
        ) : null}
        {waiting ? (
          <p className="text-sm text-muted-foreground">
            Si se libera un cupo te avisamos y tendrás {offerMinutes} minutos
            para aceptarlo.
          </p>
        ) : null}

        <DialogFooter className="gap-2 sm:justify-between">
          <Button variant="ghost" onClick={onClose}>
            Cerrar
          </Button>
          {cancelled ? null : confirmed && booking ? (
            <CancelBookingButton
              booking={booking}
              busy={busy}
              onConfirm={() => cancel.mutate(booking.id)}
            />
          ) : confirmed && session.my_booking_id ? (
            <Button
              variant={isLate ? "destructive" : "outline"}
              disabled={busy}
              onClick={() => cancel.mutate(session.my_booking_id ?? "")}
            >
              {isLate ? "Cancelar sin devolución" : "Cancelar reserva"}
            </Button>
          ) : offered && session.my_waitlist_id ? (
            <div className="flex gap-2">
              <Button
                variant="outline"
                disabled={busy}
                onClick={() => decline.mutate(session.my_waitlist_id ?? "")}
              >
                Rechazar
              </Button>
              <Button
                disabled={busy}
                onClick={() => accept.mutate(session.my_waitlist_id ?? "")}
              >
                Aceptar cupo
              </Button>
            </div>
          ) : waiting ? (
            <Button
              variant="outline"
              disabled={busy}
              onClick={() => leave.mutate(session.id)}
            >
              Salir de la lista
            </Button>
          ) : window !== "open" ? null : session.spots_left > 0 ? (
            <Button
              disabled={busy}
              onClick={() => book.mutate({ id: session.id, key: bookKey })}
            >
              {book.isPending ? "Reservando…" : "Reservar (1 crédito)"}
            </Button>
          ) : (
            <Button
              variant="secondary"
              disabled={busy}
              onClick={() => join.mutate(session.id)}
            >
              Unirme a la lista de espera
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
