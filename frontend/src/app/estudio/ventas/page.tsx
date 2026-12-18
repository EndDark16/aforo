"use client";

import { Plus } from "lucide-react";

import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
} from "@/components/states";
import { ResponsiveTable } from "@/components/responsive-table";
import { SellDialog } from "@/components/staff/sell-dialog";
import { Button } from "@/components/ui/button";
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
          <ResponsiveTable
            label="Ventas"
            rows={sales.items}
            rowKey={(p) => p.id}
            columns={[
              {
                header: "Fecha",
                className: "whitespace-nowrap",
                cell: (p) => capitalize(formatDateTime(p.created_at, timezone)),
              },
              { header: "Cliente", card: "title", cell: (p) => p.client_name },
              {
                header: "Paquete",
                className: "hidden md:table-cell",
                card: "hidden",
                cell: (p) => p.package_name,
              },
              {
                header: "Medio",
                className: "hidden sm:table-cell",
                card: "hidden",
                cell: (p) => PAYMENT_METHOD[p.method] ?? p.method,
              },
              {
                header: "Vendió",
                className: "hidden lg:table-cell",
                cell: (p) => p.seller_name,
                cardCell: (p) =>
                  `${PAYMENT_METHOD[p.method] ?? p.method} · ${p.package_name} · vendió ${p.seller_name}`,
              },
              {
                header: "Valor",
                className: "text-right font-medium tabular-nums",
                card: "value",
                cell: (p) => formatCOP(p.amount_cop),
              },
            ]}
          />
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
