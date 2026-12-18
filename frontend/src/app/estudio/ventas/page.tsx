"use client";

import { Plus } from "lucide-react";

import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
} from "@/components/states";
import { SellDialog } from "@/components/staff/sell-dialog";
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
import {
  PAYMENT_METHOD,
  capitalize,
  formatCOP,
  formatDateTime,
} from "@/lib/format";
import { qk } from "@/lib/queries";
import type { Member, Purchase } from "@/lib/types";

export default function SalesPage() {
  const { timezone } = useAuth();
  const sales = usePaged<Purchase>(qk.purchases, "/v1/purchases");
  const clients = usePaged<Member>(qk.clients, "/v1/clients", {}, 100);

  return (
    <>
      <PageHeader
        title="Ventas"
        description="Paquetes vendidos en el estudio."
        actions={
          <SellDialog
            clients={clients.items}
            trigger={
              <Button>
                <Plus className="size-4" aria-hidden /> Nueva venta
              </Button>
            }
          />
        }
      />
      {sales.isPending ? (
        <LoadingRows />
      ) : sales.isError ? (
        <ErrorState error={sales.error} onRetry={() => void sales.refetch()} />
      ) : sales.items.length === 0 ? (
        <EmptyState title="Aún no hay ventas." />
      ) : (
        <div className="rounded-xl border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Fecha</TableHead>
                <TableHead>Cliente</TableHead>
                <TableHead className="hidden md:table-cell">Paquete</TableHead>
                <TableHead className="hidden sm:table-cell">Medio</TableHead>
                <TableHead className="hidden lg:table-cell">Vendió</TableHead>
                <TableHead className="text-right">Valor</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {sales.items.map((p) => (
                <TableRow key={p.id}>
                  <TableCell className="whitespace-nowrap">
                    {capitalize(formatDateTime(p.created_at, timezone))}
                  </TableCell>
                  <TableCell>{p.client_name}</TableCell>
                  <TableCell className="hidden md:table-cell">
                    {p.package_name}
                  </TableCell>
                  <TableCell className="hidden sm:table-cell">
                    {PAYMENT_METHOD[p.method] ?? p.method}
                  </TableCell>
                  <TableCell className="hidden lg:table-cell">
                    {p.seller_name}
                  </TableCell>
                  <TableCell className="text-right font-medium tabular-nums">
                    {formatCOP(p.amount_cop)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      {sales.hasNextPage ? (
        <Button
          variant="outline"
          className="mt-3"
          onClick={() => void sales.fetchNextPage()}
          disabled={sales.isFetchingNextPage}
        >
          Ver más
        </Button>
      ) : null}
    </>
  );
}
