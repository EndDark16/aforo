"use client";

import { useQuery } from "@tanstack/react-query";
import { Copy, Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { OwnerOnly } from "@/components/staff/owner-only";
import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
} from "@/components/states";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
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
import { qk } from "@/lib/queries";
import type { CoachCreated, Member, Page } from "@/lib/types";

function NewCoachDialog() {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ full_name: "", email: "", phone: "" });
  const [created, setCreated] = useState<CoachCreated | null>(null);
  const create = useAction({
    run: () =>
      api<CoachCreated>("/v1/coaches", {
        method: "POST",
        body: {
          full_name: form.full_name.trim(),
          email: form.email.trim(),
          phone: form.phone.trim() || null,
        },
      }),
    success: "Coach agregado.",
    invalidate: [qk.coaches],
    onSuccess: setCreated,
  });
  const close = (next: boolean) => {
    setOpen(next);
    if (!next) {
      setCreated(null);
      setForm({ full_name: "", email: "", phone: "" });
    }
  };
  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogTrigger asChild>
        <Button>
          <Plus className="size-4" aria-hidden /> Agregar coach
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Agregar coach</DialogTitle>
          <DialogDescription>
            Recibirá una contraseña temporal que deberá cambiar al ingresar.
          </DialogDescription>
        </DialogHeader>
        {created ? (
          created.temporary_password ? (
            <Alert>
              <AlertTitle>
                Contraseña temporal de {created.coach.full_name}
              </AlertTitle>
              <AlertDescription className="space-y-2">
                <p>Compártela por un canal privado. No se volverá a mostrar.</p>
                <div className="flex items-center gap-2">
                  <code className="rounded bg-muted px-2 py-1 font-mono text-sm">
                    {created.temporary_password}
                  </code>
                  <Button
                    size="icon"
                    variant="outline"
                    aria-label="Copiar contraseña"
                    onClick={() =>
                      void navigator.clipboard
                        .writeText(created.temporary_password)
                        .then(() => toast.success("Contraseña copiada."))
                    }
                  >
                    <Copy className="size-4" />
                  </Button>
                </div>
              </AlertDescription>
            </Alert>
          ) : (
            <Alert>
              <AlertDescription>
                {created.coach.full_name} ya tenía cuenta en Aforo: puede
                ingresar a tu estudio con su contraseña actual.
              </AlertDescription>
            </Alert>
          )
        ) : (
          <form
            id="coach-form"
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              create.mutate();
            }}
          >
            <div className="space-y-1.5">
              <Label htmlFor="coach-name">Nombre</Label>
              <Input
                id="coach-name"
                required
                minLength={2}
                value={form.full_name}
                onChange={(e) =>
                  setForm({ ...form, full_name: e.target.value })
                }
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="coach-email">Correo</Label>
              <Input
                id="coach-email"
                type="email"
                required
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="coach-phone">Celular (opcional)</Label>
              <Input
                id="coach-phone"
                type="tel"
                value={form.phone}
                onChange={(e) => setForm({ ...form, phone: e.target.value })}
              />
            </div>
          </form>
        )}
        <DialogFooter>
          {created ? (
            <Button onClick={() => close(false)}>Listo</Button>
          ) : (
            <Button type="submit" form="coach-form" disabled={create.isPending}>
              Agregar
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Team() {
  const coaches = useQuery({
    queryKey: qk.coaches,
    queryFn: () => api<Page<Member>>("/v1/coaches"),
  });
  const toggle = useAction({
    run: (c: Member) =>
      api<Member>(`/v1/coaches/${c.user_id}`, {
        method: "PATCH",
        body: { active: !c.active },
      }),
    success: (c) =>
      c.active
        ? `${c.full_name} puede ingresar de nuevo.`
        : `${c.full_name} ya no puede ingresar.`,
    invalidate: [qk.coaches],
  });
  if (coaches.isPending) return <LoadingRows />;
  if (coaches.isError)
    return (
      <ErrorState
        error={coaches.error}
        onRetry={() => void coaches.refetch()}
      />
    );
  return (
    <>
      <PageHeader
        title="Equipo"
        description="Coaches que toman asistencia y venden paquetes."
        actions={<NewCoachDialog />}
      />
      {coaches.data.items.length === 0 ? (
        <EmptyState title="Aún no tienes coaches.">
          Agrega el primero con «Agregar coach»: recibirá una contraseña
          temporal.
        </EmptyState>
      ) : null}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {coaches.data.items.map((c) => (
          <Card key={c.user_id}>
            <CardContent className="flex items-center gap-3">
              <div className="min-w-0 flex-1">
                <p className="font-medium">{c.full_name}</p>
                <p className="truncate text-sm text-muted-foreground">
                  {c.email}
                  {c.phone ? ` · ${c.phone}` : ""}
                </p>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <Switch
                  checked={c.active}
                  onCheckedChange={() => toggle.mutate(c)}
                />{" "}
                Activo
              </label>
            </CardContent>
          </Card>
        ))}
      </div>
    </>
  );
}

export default function TeamPage() {
  return (
    <OwnerOnly>
      <Team />
    </OwnerOnly>
  );
}
