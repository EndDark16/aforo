"use client";

import { ResponsiveTable } from "@/components/responsive-table";
import { OwnerOnly } from "@/components/staff/owner-only";
import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
} from "@/components/states";
import { Button } from "@/components/ui/button";
import { usePaged } from "@/hooks/use-paged";
import { useAuth } from "@/lib/auth";
import { capitalize, formatDateTime } from "@/lib/format";
import { qk } from "@/lib/queries";
import type { AuditEntry } from "@/lib/types";

const ACTIONS: Record<string, string> = {
  "attendance.marked": "Asistencia marcada",
  "auth.password_changed": "Cambio de contraseña",
  "auth.refresh_reuse_detected": "Sesión revocada por reutilización",
  "booking.cancelled": "Reserva cancelada",
  "booking.confirmed": "Reserva confirmada",
  "class_type.created": "Tipo de clase creado",
  "class_type.deactivated": "Tipo de clase desactivado",
  "class_type.updated": "Tipo de clase modificado",
  "client.registered": "Cliente registrado",
  "coach.created": "Coach agregado",
  "coach.updated": "Coach modificado",
  "package.created": "Paquete creado",
  "package.deactivated": "Paquete desactivado",
  "package.updated": "Paquete modificado",
  "purchase.created": "Venta registrada",
  "schedule.generated": "Clases generadas",
  "session.cancelled": "Clase cancelada",
  "session.updated": "Clase modificada",
  "studio.created": "Estudio creado",
  "studio.updated": "Ajustes del estudio",
  "template.created": "Horario creado",
  "template.deactivated": "Horario desactivado",
  "template.updated": "Horario modificado",
  "waitlist.joined": "Entró a lista de espera",
  "waitlist.left": "Salió de lista de espera",
  "waitlist.declined": "Rechazó cupo",
};

function summarize(value: Record<string, unknown> | null | undefined): string {
  if (!value) return "";
  return Object.entries(value)
    .map(
      ([k, v]) =>
        `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`,
    )
    .join(", ");
}

function Audit() {
  const { timezone } = useAuth();
  const audit = usePaged<AuditEntry>(qk.audit, "/v1/audit", {}, 50);
  if (audit.isPending) return <LoadingRows />;
  if (audit.isError)
    return (
      <ErrorState error={audit.error} onRetry={() => void audit.refetch()} />
    );
  return (
    <>
      <PageHeader
        title="Auditoría"
        description="Registro inmutable de las acciones sensibles del estudio."
      />
      {audit.items.length === 0 ? (
        <EmptyState title="Sin registros todavía." />
      ) : (
        <div className="rounded-xl border">
          <ResponsiveTable
            label="Registro de auditoría"
            rows={audit.items}
            rowKey={(e) => e.id}
            columns={[
              {
                header: "Fecha",
                className: "whitespace-nowrap",
                cell: (e) => capitalize(formatDateTime(e.created_at, timezone)),
              },
              {
                header: "Acción",
                card: "title",
                cell: (e) => ACTIONS[e.action] ?? e.action,
              },
              {
                header: "Quién",
                cell: (e) => e.actor_name ?? "Sistema",
              },
              {
                header: "Cambio",
                className: "hidden text-xs text-muted-foreground lg:table-cell",
                card: "hidden",
                cell: (e) => (
                  // A table cell ignores max-width; the block inside it does not.
                  <span
                    className="block max-w-sm truncate"
                    title={summarize(e.after)}
                  >
                    {e.before ? `${summarize(e.before)} → ` : ""}
                    {summarize(e.after)}
                  </span>
                ),
              },
            ]}
          />
        </div>
      )}
      {audit.hasNextPage ? (
        <Button
          variant="outline"
          className="mt-3"
          onClick={() => void audit.fetchNextPage()}
          disabled={audit.isFetchingNextPage}
        >
          Ver más
        </Button>
      ) : null}
    </>
  );
}

export default function AuditPage() {
  return (
    <OwnerOnly>
      <Audit />
    </OwnerOnly>
  );
}
