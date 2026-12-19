"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { ResponsiveTable } from "@/components/responsive-table";
import { OwnerOnly } from "@/components/staff/owner-only";
import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
} from "@/components/states";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { usePaged } from "@/hooks/use-paged";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { capitalize, formatDateTime } from "@/lib/format";
import { qk } from "@/lib/queries";
import type { AuditEntry } from "@/lib/types";

const ALL = "all";

/** The kinds of action the API filters by (`kind`), in the words of the studio. */
const KINDS: [value: string, label: string][] = [
  ["bookings", "Reservas"],
  ["attendance", "Asistencia"],
  ["waitlist", "Lista de espera"],
  ["sales", "Ventas"],
  ["clients", "Clientes"],
  ["schedule", "Clases y horario"],
  ["packages", "Paquetes"],
  ["team", "Equipo"],
  ["settings", "Ajustes"],
  ["security", "Accesos"],
];

/** Ids and raw values, out of the way until someone asks for them (audit I15). */
function TechnicalData({ entry }: { entry: AuditEntry }) {
  return (
    <details className="mt-1 text-xs text-muted-foreground">
      <summary className="cursor-pointer select-none">
        Ver datos técnicos
      </summary>
      <pre className="mt-1 max-w-full overflow-x-auto rounded-md bg-muted p-2 whitespace-pre-wrap break-all">
        {JSON.stringify(
          {
            action: entry.action,
            entity: entry.entity,
            entity_id: entry.entity_id,
            before: entry.before,
            after: entry.after,
          },
          null,
          2,
        )}
      </pre>
    </details>
  );
}

function Audit() {
  const { timezone } = useAuth();
  const [kind, setKind] = useState(ALL);
  const [person, setPerson] = useState(ALL);
  const people = useQuery({
    queryKey: [...qk.audit, "people"],
    queryFn: () => api<{ id: string; full_name: string }[]>("/v1/audit/people"),
  });
  const audit = usePaged<AuditEntry>(
    qk.audit,
    "/v1/audit",
    {
      kind: kind === ALL ? undefined : kind,
      person_id: person === ALL ? undefined : person,
    },
    50,
  );

  return (
    <>
      <PageHeader
        title="Auditoría"
        description="Registro inmutable de las acciones sensibles del estudio."
      />
      <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:max-w-2xl">
        <div className="space-y-1.5">
          <Label htmlFor="audit-kind">Tipo de acción</Label>
          <Select value={kind} onValueChange={setKind}>
            <SelectTrigger id="audit-kind" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>Todas las acciones</SelectItem>
              {KINDS.map(([value, label]) => (
                <SelectItem key={value} value={value}>
                  {label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="audit-person">Persona</Label>
          <Select value={person} onValueChange={setPerson}>
            <SelectTrigger id="audit-person" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>Todas las personas</SelectItem>
              {(people.data ?? []).map((p) => (
                <SelectItem key={p.id} value={p.id}>
                  {p.full_name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>
      {audit.isPending ? (
        <LoadingRows />
      ) : audit.isError ? (
        <ErrorState error={audit.error} onRetry={() => void audit.refetch()} />
      ) : audit.items.length === 0 ? (
        <EmptyState
          title={
            kind === ALL && person === ALL
              ? "Sin registros todavía."
              : "Nada coincide con estos filtros."
          }
        />
      ) : (
        <div className="rounded-xl border">
          <ResponsiveTable
            label="Registro de auditoría"
            rows={audit.items}
            rowKey={(e) => e.id}
            columns={[
              {
                header: "Fecha",
                className: "w-44 whitespace-nowrap align-top",
                card: "meta",
                cell: (e) => capitalize(formatDateTime(e.created_at, timezone)),
              },
              {
                header: "Qué pasó",
                card: "title",
                className: "align-top whitespace-normal",
                cell: (e) => (
                  <div className="min-w-0">
                    <p className="font-normal break-words">{e.summary}</p>
                    <TechnicalData entry={e} />
                  </div>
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
