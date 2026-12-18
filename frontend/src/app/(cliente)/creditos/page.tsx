"use client";

import { useQuery } from "@tanstack/react-query";

import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
} from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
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

  return (
    <>
      <PageHeader
        title="Mis créditos"
        description="Se usa primero el paquete que vence antes."
      />
      <div className="grid gap-4 sm:grid-cols-3">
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
            <EmptyState title="Aún no tienes paquetes." />
          ) : null}
          {lots.map((lot) => (
            <Card
              key={lot.id}
              className={
                lot.expired || lot.remaining === 0 ? "opacity-60" : undefined
              }
            >
              <CardContent className="flex items-center justify-between gap-3">
                <div>
                  <p className="font-medium">
                    {lot.remaining} de {lot.granted} créditos
                  </p>
                  <p className="text-sm text-muted-foreground">
                    {lot.expired ? "Venció" : "Vence"} el{" "}
                    {formatShortDay(lot.expires_at, timezone)}
                  </p>
                </div>
                {lot.expired ? (
                  <Badge variant="secondary">Vencido</Badge>
                ) : lot.remaining === 0 ? (
                  <Badge variant="secondary">Usado</Badge>
                ) : (
                  <Badge>Activo</Badge>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      </div>

      <h2 className="mt-10 mb-3 text-lg font-semibold">Movimientos</h2>
      {ledger.isError ? (
        <ErrorState
          error={ledger.error}
          onRetry={() => void ledger.refetch()}
        />
      ) : ledger.items.length === 0 && !ledger.isPending ? (
        <EmptyState title="Sin movimientos todavía." />
      ) : (
        <div className="rounded-xl border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Fecha</TableHead>
                <TableHead>Movimiento</TableHead>
                <TableHead className="text-right">Créditos</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {ledger.items.map((e) => (
                <TableRow key={e.id}>
                  <TableCell className="whitespace-nowrap">
                    {capitalize(formatDateTime(e.created_at, timezone))}
                  </TableCell>
                  <TableCell>
                    {LEDGER_REASON[e.reason] ?? e.reason}
                    {e.class_name && e.session_starts_at ? (
                      <span className="text-muted-foreground">
                        {" "}
                        · {e.class_name}{" "}
                        {formatShortDay(e.session_starts_at, timezone)}
                      </span>
                    ) : null}
                  </TableCell>
                  <TableCell
                    className={`text-right font-medium tabular-nums ${e.delta > 0 ? "text-emerald-700" : e.delta < 0 ? "text-destructive" : ""}`}
                  >
                    {e.delta > 0 ? `+${e.delta}` : e.delta}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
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
