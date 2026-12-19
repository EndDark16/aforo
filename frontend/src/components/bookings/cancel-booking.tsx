"use client";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { useNow } from "@/hooks/use-now";
import { useAuth } from "@/lib/auth";
import { cancelDeadline, cancelsLate } from "@/lib/booking";
import { formatShortDay, formatTime } from "@/lib/format";
import type { MyBooking } from "@/lib/types";

/**
 * Cancel one booking after saying which class it is and what happens to the credit (audit I9).
 * Staff working from the file pass the client's name so the wording speaks about them.
 */
export function CancelBookingButton({
  booking,
  onConfirm,
  busy,
  clientName,
}: {
  booking: MyBooking;
  onConfirm: () => void;
  busy?: boolean;
  clientName?: string;
}) {
  const { timezone } = useAuth();
  const now = useNow(30_000);
  const late = cancelsLate(booking, now);
  const when = `${formatShortDay(booking.starts_at, timezone)} a las ${formatTime(booking.starts_at, timezone)}`;
  const credit = clientName
    ? late
      ? `Ya pasó el límite de cancelación: ${clientName} libera el cupo pero no recupera el crédito.`
      : `Se libera el cupo y ${clientName} recupera el crédito.`
    : late
      ? "Ya pasó el límite de cancelación: liberas el cupo pero no se devuelve el crédito."
      : "Liberas el cupo y te devolvemos el crédito.";
  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>
        <Button
          size="sm"
          variant={late ? "destructive" : "outline"}
          disabled={busy}
        >
          {late ? "Cancelar sin devolución" : "Cancelar"}
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>
            ¿Cancelar {booking.class_name} del {when}?
          </AlertDialogTitle>
          <AlertDialogDescription>{credit}</AlertDialogDescription>
        </AlertDialogHeader>
        {late ? null : (
          <p className="text-sm text-muted-foreground">
            {cancelDeadline(booking, timezone)}
          </p>
        )}
        <AlertDialogFooter>
          <AlertDialogCancel>Volver</AlertDialogCancel>
          <AlertDialogAction
            onClick={onConfirm}
            className={
              late
                ? "bg-destructive text-white hover:bg-destructive/90"
                : undefined
            }
          >
            {late ? "Sí, cancelar sin devolución" : "Sí, cancelar"}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
