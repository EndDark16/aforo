"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useAction } from "@/hooks/use-action";
import { api, newIdempotencyKey } from "@/lib/api";
import { PAYMENT_METHOD, formatCOP } from "@/lib/format";
import { qk } from "@/lib/queries";
import type { Member, Package, PaymentMethod, Purchase } from "@/lib/types";

interface Props {
  client?: Pick<Member, "user_id" | "full_name">;
  clients?: Pick<Member, "user_id" | "full_name">[];
  trigger: React.ReactNode;
}

export function SellDialog({ client, clients = [], trigger }: Props) {
  const [open, setOpen] = useState(false);
  const [clientId, setClientId] = useState(client?.user_id ?? "");
  const [packageId, setPackageId] = useState("");
  const [method, setMethod] = useState<PaymentMethod>("cash");
  const [note, setNote] = useState("");
  // A fresh key each time the dialog opens; retries of the same sale reuse it.
  const key = useMemo(() => (open ? newIdempotencyKey() : ""), [open]);
  const packages = useQuery({
    queryKey: qk.packages,
    queryFn: () => api<Package[]>("/v1/packages"),
    enabled: open,
  });
  const selected = packages.data?.find((p) => p.id === packageId);

  const sell = useAction({
    run: () =>
      api<Purchase>("/v1/purchases", {
        method: "POST",
        idempotencyKey: key,
        body: {
          client_id: clientId,
          package_id: packageId,
          method,
          note: note.trim() || null,
        },
      }),
    success: (p) =>
      `Venta registrada: ${p.credits ?? ""} créditos para ${p.client_name ?? "el cliente"}.`,
    invalidate: [qk.purchases, qk.clients, qk.reports],
    onSuccess: () => {
      setOpen(false);
      setPackageId("");
      setNote("");
    },
  });

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>{trigger}</DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Vender paquete</DialogTitle>
          <DialogDescription>
            {client
              ? `Para ${client.full_name}.`
              : "Registra un pago recibido en el estudio."}
          </DialogDescription>
        </DialogHeader>
        <form
          id="sell-form"
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (clientId && packageId) sell.mutate();
          }}
        >
          {!client ? (
            <div className="space-y-1.5">
              <Label htmlFor="sell-client">Cliente</Label>
              <Select value={clientId} onValueChange={setClientId}>
                <SelectTrigger id="sell-client" className="w-full">
                  <SelectValue placeholder="Elige un cliente" />
                </SelectTrigger>
                <SelectContent>
                  {clients.map((c) => (
                    <SelectItem key={c.user_id} value={c.user_id}>
                      {c.full_name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          ) : null}
          <div className="space-y-1.5">
            <Label htmlFor="sell-package">Paquete</Label>
            <Select value={packageId} onValueChange={setPackageId}>
              <SelectTrigger id="sell-package" className="w-full">
                <SelectValue placeholder="Elige un paquete" />
              </SelectTrigger>
              <SelectContent>
                {(packages.data ?? []).map((p) => (
                  <SelectItem key={p.id} value={p.id}>
                    {p.name} · {p.credits} clases · {p.validity_days} días ·{" "}
                    {formatCOP(p.price_cop)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="sell-method">Medio de pago</Label>
            <Select
              value={method}
              onValueChange={(v) => setMethod(v as PaymentMethod)}
            >
              <SelectTrigger id="sell-method" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {Object.entries(PAYMENT_METHOD).map(([value, label]) => (
                  <SelectItem key={value} value={value}>
                    {label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="sell-note">Nota (opcional)</Label>
            <Textarea
              id="sell-note"
              maxLength={500}
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </div>
          {selected ? (
            <p className="rounded-lg bg-accent p-3 text-sm">
              Total a cobrar: <strong>{formatCOP(selected.price_cop)}</strong>
            </p>
          ) : null}
        </form>
        <DialogFooter>
          <Button
            type="submit"
            form="sell-form"
            disabled={!clientId || !packageId || sell.isPending}
          >
            {sell.isPending ? "Registrando…" : "Registrar venta"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
