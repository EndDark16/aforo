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
          placeholder="Buscar por nombre o correo"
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
        />
      ) : (
        <div className="rounded-xl border">
          <ResponsiveTable
            label="Clientes"
            rows={clients.items}
            rowKey={(c) => c.user_id}
            columns={[
              {
                header: "Nombre",
                card: "title",
                cell: (c) => (
                  <Link
                    href={`/estudio/clientes/${c.user_id}`}
                    className="font-medium text-primary hover:underline"
                  >
                    {c.full_name}
                  </Link>
                ),
              },
              {
                header: "Correo",
                className: "hidden md:table-cell",
                cell: (c) => c.email,
              },
              {
                header: "Celular",
                className: "hidden sm:table-cell",
                cell: (c) => c.phone ?? "—",
              },
              {
                header: "Estado",
                card: "value",
                cell: (c) =>
                  c.blocked_until && new Date(c.blocked_until) > now ? (
                    <StatusBadge kind="member" status="blocked">
                      Bloqueado hasta{" "}
                      {formatShortDay(c.blocked_until, timezone)}
                    </StatusBadge>
                  ) : c.active ? (
                    <StatusBadge kind="member" status="active" />
                  ) : (
                    <StatusBadge kind="member" status="inactive" />
                  ),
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
