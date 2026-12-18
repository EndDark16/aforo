"use client";

import { OwnerOnly } from "@/components/staff/owner-only";
import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
} from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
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
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Fecha</TableHead>
                <TableHead>Acción</TableHead>
                <TableHead>Quién</TableHead>
                <TableHead className="hidden lg:table-cell">Cambio</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {audit.items.map((e) => (
                <TableRow key={e.id}>
                  <TableCell className="whitespace-nowrap">
                    {capitalize(formatDateTime(e.created_at, timezone))}
                  </TableCell>
                  <TableCell>{ACTIONS[e.action] ?? e.action}</TableCell>
                  <TableCell>{e.actor_name ?? "Sistema"}</TableCell>
                  <TableCell
                    className="hidden max-w-md truncate text-xs text-muted-foreground lg:table-cell"
                    title={summarize(e.after)}
                  >
                    {e.before ? `${summarize(e.before)} → ` : ""}
                    {summarize(e.after)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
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
