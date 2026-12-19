"use client";

import { Search } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
} from "@/components/states";
import { ResponsiveTable } from "@/components/responsive-table";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useDebounced } from "@/hooks/use-debounced";
import { usePaged } from "@/hooks/use-paged";
import { useAuth } from "@/lib/auth";
import { formatShortDay } from "@/lib/format";
import { qk } from "@/lib/queries";
import type { Member } from "@/lib/types";

export default function ClientsPage() {
  const { timezone } = useAuth();
  const [search, setSearch] = useState("");
  const q = useDebounced(search.trim());
  const clients = usePaged<Member>(qk.clients, "/v1/clients", {
    q: q || undefined,
  });
  const now = new Date();

  return (
    <>
      <PageHeader title="Clientes" />
      <div className="relative mb-4 max-w-sm">
        <Search
          className="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
          aria-hidden
        />
        <Input
          className="pl-9"
          placeholder="Buscar por nombre, correo o celular"
          aria-label="Buscar clientes"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>
      {clients.isPending ? (
        <LoadingRows />
      ) : clients.isError ? (
        <ErrorState
          error={clients.error}
          onRetry={() => void clients.refetch()}
        />
      ) : clients.items.length === 0 ? (
        <EmptyState
          title={
            q
              ? "No hay clientes con esa búsqueda."
              : "Aún no hay clientes registrados."
          }
          action={
            q
              ? undefined
              : { label: "Vender a un cliente nuevo", href: "/estudio/ventas" }
          }
        >
          {q
            ? "Prueba con parte del nombre, el correo o el celular."
            : "Comparte el enlace de tu estudio (en Ajustes) o regístralos al venderles un paquete."}
        </EmptyState>
      ) : (
        <div className="rounded-xl border">
          <ResponsiveTable
            label="Clientes"
            rows={clients.items}
            rowKey={(c) => c.user_id}
            // The whole row opens the file: the name's link stretches over it (audit I8).
            rowClassName="relative hover:bg-muted/50"
            columns={[
              {
                header: "Nombre",
                card: "title",
                cell: (c) => (
                  <>
                    <Link
                      href={`/estudio/clientes/${c.user_id}`}
                      className="font-medium after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:ring-3 focus-visible:after:ring-ring/50"
                    >
                      {c.full_name}
                    </Link>
                    <MemberStatus member={c} now={now} timezone={timezone} />
                  </>
                ),
              },
              {
                header: "Correo",
                className: "hidden md:table-cell",
                cell: (c) => c.email,
              },
              {
                header: "Créditos",
                card: "value",
                className: "tabular-nums",
                cell: (c) => c.credits_available ?? 0,
                cardCell: (c) =>
                  `${c.credits_available ?? 0} ${c.credits_available === 1 ? "crédito" : "créditos"}`,
              },
              {
                header: "Próximo vencimiento",
                cell: (c) =>
                  c.next_expiry ? formatShortDay(c.next_expiry, timezone) : "—",
                cardCell: (c) =>
                  c.next_expiry
                    ? `Vencen el ${formatShortDay(c.next_expiry, timezone)}`
                    : "Sin créditos vigentes",
              },
              {
                header: "Última visita",
                cell: (c) =>
                  c.last_visit
                    ? formatShortDay(c.last_visit, timezone)
                    : "Nunca",
                cardCell: (c) =>
                  c.last_visit
                    ? `Última visita el ${formatShortDay(c.last_visit, timezone)}`
                    : "Aún no ha venido",
              },
            ]}
          />
        </div>
      )}
      {clients.hasNextPage ? (
        <Button
          variant="outline"
          className="mt-3"
          onClick={() => void clients.fetchNextPage()}
          disabled={clients.isFetchingNextPage}
        >
          Ver más
        </Button>
      ) : null}
    </>
  );
}

/** Only what is out of the ordinary: an active client needs no label (audit I8). */
function MemberStatus({
  member,
  now,
  timezone,
}: {
  member: Member;
  now: Date;
  timezone: string;
}) {
  if (member.blocked_until && new Date(member.blocked_until) > now)
    return (
      <StatusBadge kind="member" status="blocked" className="ml-2">
        Bloqueada hasta {formatShortDay(member.blocked_until, timezone)}
      </StatusBadge>
    );
  if (!member.active)
    return <StatusBadge kind="member" status="inactive" className="ml-2" />;
  return null;
}
