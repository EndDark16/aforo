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
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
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
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Nombre</TableHead>
                <TableHead className="hidden md:table-cell">Correo</TableHead>
                <TableHead className="hidden sm:table-cell">Celular</TableHead>
                <TableHead>Estado</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {clients.items.map((c) => {
                const blocked =
                  c.blocked_until && new Date(c.blocked_until) > now;
                return (
                  <TableRow key={c.user_id}>
                    <TableCell>
                      <Link
                        href={`/estudio/clientes/${c.user_id}`}
                        className="font-medium text-primary hover:underline"
                      >
                        {c.full_name}
                      </Link>
                    </TableCell>
                    <TableCell className="hidden md:table-cell">
                      {c.email}
                    </TableCell>
                    <TableCell className="hidden sm:table-cell">
                      {c.phone ?? "—"}
                    </TableCell>
                    <TableCell>
                      {blocked && c.blocked_until ? (
                        <Badge variant="destructive">
                          Bloqueado hasta{" "}
                          {formatShortDay(c.blocked_until, timezone)}
                        </Badge>
                      ) : c.active ? (
                        <Badge variant="secondary">Activo</Badge>
                      ) : (
                        <Badge variant="outline">Inactivo</Badge>
                      )}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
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
