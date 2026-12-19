"use client";

import { useQuery } from "@tanstack/react-query";

import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
} from "@/components/states";
import { ResponsiveTable } from "@/components/responsive-table";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { usePaged } from "@/hooks/use-paged";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  LEDGER_REASON,
  capitalize,
  formatDateTime,
  formatShortDay,
} from "@/lib/format";
import { qk } from "@/lib/queries";
import type { Credits, LedgerEntry } from "@/lib/types";

export default function CreditsPage() {
  const { timezone } = useAuth();
  const credits = useQuery({
    queryKey: qk.credits,
    queryFn: () => api<Credits>("/v1/me/credits"),
  });
  const ledger = usePaged<LedgerEntry>(qk.ledger, "/v1/me/ledger");

  if (credits.isPending) return <LoadingRows />;
  if (credits.isError)
    return (
      <ErrorState
        error={credits.error}
        onRetry={() => void credits.refetch()}
      />
    );
  const lots = credits.data.lots;
  const isLive = (l: (typeof lots)[number]) => !l.expired && l.remaining > 0;
  const live = lots.filter(isLive);
  const previous = lots.filter((l) => !isLive(l));

  return (
    <>
      <PageHeader
        title="Mis créditos"
        description="Se usa primero el paquete que vence antes."
      />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Card className="sm:col-span-1">
          <CardHeader>
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Disponibles
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p
              className="text-4xl font-semibold"
              data-testid="credits-available"
            >
              {credits.data.available}
            </p>
            <p className="mt-1 text-sm text-muted-foreground">
              Compra paquetes en la recepción del estudio.
            </p>
          </CardContent>
        </Card>
        <div className="space-y-2 sm:col-span-2">
          {lots.length === 0 ? (
            <EmptyState title="Aún no tienes paquetes.">
              Cómpralos en la recepción del estudio; aparecen aquí al momento.
            </EmptyState>
          ) : null}
          {live.map((lot) => (
            <LotCard key={lot.id} lot={lot} timezone={timezone} />
          ))}
          {live.length === 0 && lots.length > 0 ? (
            <p className="text-sm text-muted-foreground">
              No tienes paquetes vigentes. Compra uno en la recepción del
              estudio.
            </p>
          ) : null}
          {previous.length > 0 ? (
            // Used up or expired packages wait folded, out of the way (audit I11).
            <details className="group rounded-xl border p-3">
              <summary className="cursor-pointer text-sm font-medium">
                Paquetes anteriores ({previous.length})
              </summary>
              <div className="mt-3 space-y-2">
                {previous.map((lot) => (
                  <LotCard key={lot.id} lot={lot} timezone={timezone} />
                ))}
              </div>
            </details>
          ) : null}
        </div>
      </div>

      <h2 className="mt-10 mb-3 text-lg font-semibold">Movimientos</h2>
      {ledger.isError ? (
        <ErrorState
          error={ledger.error}
          onRetry={() => void ledger.refetch()}
        />
      ) : ledger.items.length === 0 && !ledger.isPending ? (
        <EmptyState
          title="Sin movimientos todavía."
          action={{ label: "Reservar una clase", href: "/reservar" }}
        >
          Cada compra, reserva y devolución queda anotada aquí.
        </EmptyState>
      ) : (
        <div className="rounded-xl border">
          <ResponsiveTable
            label="Movimientos de créditos"
            rows={ledger.items}
            rowKey={(e) => e.id}
            columns={[
              {
                header: "Fecha",
                className: "whitespace-nowrap",
                card: "meta",
                cell: (e) => capitalize(formatDateTime(e.created_at, timezone)),
              },
              {
                header: "Movimiento",
                card: "title",
                cell: (e) => (
                  <>
                    {LEDGER_REASON[e.reason] ?? e.reason}
                    {e.class_name && e.session_starts_at ? (
                      <span className="font-normal text-muted-foreground">
                        {" "}
                        · {e.class_name}{" "}
                        {formatShortDay(e.session_starts_at, timezone)}
                      </span>
                    ) : null}
                  </>
                ),
              },
              {
                header: "Créditos",
                className: "text-right",
                card: "value",
                cell: (e) => (
                  <span
                    className={`font-medium tabular-nums ${e.delta > 0 ? "text-emerald-700" : e.delta < 0 ? "text-destructive" : ""}`}
                  >
                    {e.delta > 0 ? `+${e.delta}` : e.delta}
                  </span>
                ),
              },
            ]}
          />
        </div>
      )}
      {ledger.hasNextPage ? (
        <Button
          variant="outline"
          className="mt-3"
          onClick={() => void ledger.fetchNextPage()}
          disabled={ledger.isFetchingNextPage}
        >
          Ver más
        </Button>
      ) : null}
    </>
  );
}

/** One package: its name, when it was bought and until when, and how much of it is left. */
function LotCard({
  lot,
  timezone,
}: {
  lot: Credits["lots"][number];
  timezone: string;
}) {
  const over = lot.expired || lot.remaining === 0;
  return (
    <Card className={over ? "opacity-70" : undefined} data-testid="credit-lot">
      <CardContent className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-medium">{lot.package_name ?? "Créditos"}</p>
          <p className="text-sm">
            {lot.remaining} de {lot.granted} disponibles
          </p>
          <p className="text-sm text-muted-foreground">
            {lot.purchased_at
              ? `Comprado el ${formatShortDay(lot.purchased_at, timezone)} · `
              : ""}
            {lot.expired ? "Venció" : "Vence"} el{" "}
            {formatShortDay(lot.expires_at, timezone)}
          </p>
        </div>
        {lot.expired ? (
          <StatusBadge kind="lot" status="expired" />
        ) : lot.remaining === 0 ? (
          <StatusBadge kind="lot" status="used" />
        ) : (
          <StatusBadge kind="lot" status="active" />
        )}
      </CardContent>
    </Card>
  );
}
