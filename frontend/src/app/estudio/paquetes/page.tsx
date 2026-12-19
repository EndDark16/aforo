"use client";

import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";

import { OwnerOnly } from "@/components/staff/owner-only";
import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
} from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { useAction } from "@/hooks/use-action";
import { api } from "@/lib/api";
import { formatCOP, parseCOP } from "@/lib/format";
import { qk } from "@/lib/queries";
import type { Package } from "@/lib/types";

function PackageDialog({ initial }: { initial?: Package }) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({
    name: initial?.name ?? "",
    credits: String(initial?.credits ?? 8),
    validity_days: String(initial?.validity_days ?? 30),
    price: initial ? formatCOP(initial.price_cop) : "",
  });
  const price = parseCOP(form.price);
  const save = useAction({
    run: () => {
      const body = {
        name: form.name.trim(),
        credits: Number(form.credits),
        validity_days: Number(form.validity_days),
        price_cop: price ?? 0,
      };
      return initial
        ? api<Package>(`/v1/packages/${initial.id}`, { method: "PATCH", body })
        : api<Package>("/v1/packages", { method: "POST", body });
    },
    success: initial ? "Paquete actualizado." : "Paquete creado.",
    invalidate: [qk.packages],
    onSuccess: () => setOpen(false),
  });
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        {initial ? (
          <Button variant="ghost" size="sm">
            Editar
          </Button>
        ) : (
          <Button>
            <Plus className="size-4" aria-hidden /> Nuevo paquete
          </Button>
        )}
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {initial ? "Editar paquete" : "Nuevo paquete"}
          </DialogTitle>
          <DialogDescription>
            Los cambios aplican a ventas futuras; las ya hechas conservan su
            precio y vigencia.
          </DialogDescription>
        </DialogHeader>
        <form
          id="package-form"
          className="grid grid-cols-1 gap-4 sm:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (price !== null) save.mutate();
          }}
        >
          <div className="space-y-1.5 sm:col-span-2">
            <Label htmlFor="pkg-name">Nombre</Label>
            <Input
              id="pkg-name"
              required
              minLength={2}
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="pkg-credits">Clases</Label>
            <Input
              id="pkg-credits"
              type="number"
              min={1}
              max={200}
              required
              value={form.credits}
              onChange={(e) => setForm({ ...form, credits: e.target.value })}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="pkg-days">Vigencia (días)</Label>
            <Input
              id="pkg-days"
              type="number"
              min={1}
              max={365}
              required
              value={form.validity_days}
              onChange={(e) =>
                setForm({ ...form, validity_days: e.target.value })
              }
            />
          </div>
          <div className="space-y-1.5 sm:col-span-2">
            <Label htmlFor="pkg-price">Precio (COP)</Label>
            <Input
              id="pkg-price"
              inputMode="numeric"
              required
              placeholder="$ 140.000"
              value={form.price}
              onChange={(e) => setForm({ ...form, price: e.target.value })}
              onBlur={() =>
                price !== null && setForm({ ...form, price: formatCOP(price) })
              }
            />
          </div>
        </form>
        <DialogFooter>
          <Button
            type="submit"
            form="package-form"
            disabled={save.isPending || price === null}
          >
            Guardar
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Packages() {
  const packages = useQuery({
    queryKey: qk.packages,
    queryFn: () =>
      api<Package[]>("/v1/packages", { query: { include_inactive: true } }),
  });
  const toggle = useAction({
    run: (p: Package) =>
      api<Package>(`/v1/packages/${p.id}`, {
        method: "PATCH",
        body: { active: !p.active },
      }),
    invalidate: [qk.packages],
  });
  if (packages.isPending) return <LoadingRows />;
  if (packages.isError)
    return (
      <ErrorState
        error={packages.error}
        onRetry={() => void packages.refetch()}
      />
    );
  return (
    <>
      <PageHeader
        title="Paquetes"
        description="Lo que vendes en recepción."
        actions={<PackageDialog />}
      />
      {packages.data.length === 0 ? (
        <EmptyState title="Crea tu primer paquete.">
          Usa «Nuevo paquete»: créditos, vigencia y precio.
        </EmptyState>
      ) : null}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {packages.data.map((p) => (
          // One control says whether it is on sale; an off package is dimmed and says so (I17).
          <Card
            key={p.id}
            data-testid="package-card"
            className={p.active ? undefined : "bg-muted/40"}
          >
            <CardContent className="space-y-2">
              <div className="flex items-start justify-between gap-2">
                <p
                  className={
                    p.active
                      ? "font-semibold"
                      : "font-semibold text-muted-foreground"
                  }
                >
                  {p.name}
                </p>
                {p.active ? null : (
                  <span className="text-xs font-medium text-muted-foreground">
                    No disponible a la venta
                  </span>
                )}
              </div>
              <p className="text-2xl font-semibold tabular-nums">
                {formatCOP(p.price_cop)}
              </p>
              <p className="text-sm text-muted-foreground">
                {p.credits} clases · vigencia {p.validity_days} días ·{" "}
                {formatCOP(Math.round(p.price_cop / p.credits))} por clase
              </p>
              <div className="flex items-center justify-between pt-2">
                <label className="flex items-center gap-2 text-sm">
                  <Switch
                    checked={p.active}
                    onCheckedChange={() => toggle.mutate(p)}
                  />
                  A la venta
                </label>
                <PackageDialog initial={p} />
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </>
  );
}

export default function PackagesPage() {
  return (
    <OwnerOnly>
      <Packages />
    </OwnerOnly>
  );
}
