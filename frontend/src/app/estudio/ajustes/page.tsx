"use client";

import { useQuery } from "@tanstack/react-query";
import { Copy } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { OwnerOnly } from "@/components/staff/owner-only";
import { ErrorState, LoadingRows, PageHeader } from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { useAction } from "@/hooks/use-action";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { qk } from "@/lib/queries";
import type { Policies, Studio } from "@/lib/types";

type NumericPolicy = Exclude<keyof Policies, "block_enabled">;

const FIELDS: {
  key: NumericPolicy;
  label: string;
  unit: string;
  min: number;
  max: number;
  help: string;
}[] = [
  {
    key: "booking_opens_days",
    label: "Abrir reservas",
    unit: "días antes",
    min: 1,
    max: 60,
    help: "Desde cuándo se puede reservar una clase.",
  },
  {
    key: "booking_closes_minutes",
    label: "Cerrar reservas",
    unit: "minutos antes",
    min: 0,
    max: 1440,
    help: "Hasta cuándo se puede reservar.",
  },
  {
    key: "cancel_cutoff_hours",
    label: "Límite para cancelar con devolución",
    unit: "horas antes",
    min: 0,
    max: 168,
    help: "Después de este límite la cancelación es tardía y no devuelve el crédito.",
  },
  {
    key: "offer_ttl_minutes",
    label: "Tiempo para aceptar un cupo",
    unit: "minutos",
    min: 5,
    max: 1440,
    help: "Cuánto dura una oferta de la lista de espera.",
  },
  {
    key: "no_show_limit",
    label: "Inasistencias para bloquear",
    unit: "inasistencias",
    min: 1,
    max: 20,
    help: "Número de inasistencias que activa el bloqueo.",
  },
  {
    key: "no_show_window_days",
    label: "Ventana de inasistencias",
    unit: "días",
    min: 1,
    max: 365,
    help: "Periodo en el que se cuentan las inasistencias.",
  },
  {
    key: "block_days",
    label: "Duración del bloqueo",
    unit: "días",
    min: 1,
    max: 90,
    help: "Cuánto tiempo no puede reservar un cliente bloqueado.",
  },
  {
    key: "session_close_after_minutes",
    label: "Cierre automático de la clase",
    unit: "minutos después",
    min: 15,
    max: 1440,
    help: "Después de esto, quien no fue marcado queda como asistió (o no asistió si ya tomaste asistencia).",
  },
];

function Settings() {
  const studio = useQuery({
    queryKey: qk.studio,
    queryFn: () => api<Studio>("/v1/studio"),
  });
  if (studio.isPending) return <LoadingRows />;
  if (studio.isError)
    return (
      <ErrorState error={studio.error} onRetry={() => void studio.refetch()} />
    );
  return <SettingsForm key={studio.dataUpdatedAt} studio={studio.data} />;
}

function SettingsForm({ studio }: { studio: Studio }) {
  const { refreshMe } = useAuth();
  const [name, setName] = useState(studio.name);
  const [policies, setPolicies] = useState<Partial<Policies>>(studio.policies);

  const save = useAction({
    run: () =>
      api<Studio>("/v1/studio", {
        method: "PATCH",
        body: { name: name.trim(), policies },
      }),
    success: "Ajustes guardados.",
    invalidate: [qk.studio],
    onSuccess: () => void refreshMe(),
  });

  const link =
    typeof window === "undefined"
      ? `/e/${studio.slug}`
      : `${window.location.origin}/e/${studio.slug}`;

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <PageHeader
        title="Ajustes"
        actions={
          <Button type="submit" disabled={save.isPending}>
            Guardar cambios
          </Button>
        }
      />
      <div className="space-y-6">
        <Card>
          <CardHeader>
            <CardTitle>Estudio</CardTitle>
            <CardDescription>Zona horaria: {studio.timezone}</CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="studio-name">Nombre</Label>
              <Input
                id="studio-name"
                required
                minLength={2}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="studio-link">Enlace para tus clientes</Label>
              <div className="flex gap-2">
                <Input id="studio-link" readOnly value={link} />
                <Button
                  type="button"
                  size="icon"
                  variant="outline"
                  aria-label="Copiar enlace"
                  onClick={() =>
                    void navigator.clipboard
                      .writeText(link)
                      .then(() => toast.success("Enlace copiado"))
                  }
                >
                  <Copy className="size-4" />
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Reglas de reserva</CardTitle>
            <CardDescription>
              Aplican a todas las clases del estudio.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-5 sm:grid-cols-2">
            {FIELDS.map((f) => (
              <div key={f.key} className="space-y-1.5">
                <Label htmlFor={f.key}>{f.label}</Label>
                <div className="flex items-center gap-2">
                  <Input
                    id={f.key}
                    type="number"
                    className="w-28"
                    min={f.min}
                    max={f.max}
                    required
                    value={policies[f.key] ?? ""}
                    onChange={(e) =>
                      setPolicies({
                        ...policies,
                        [f.key]: Number(e.target.value),
                      })
                    }
                  />
                  <span className="text-sm text-muted-foreground">
                    {f.unit}
                  </span>
                </div>
                <p className="text-xs text-muted-foreground">{f.help}</p>
              </div>
            ))}
            <label className="flex items-center gap-3 sm:col-span-2">
              <Switch
                checked={policies.block_enabled ?? true}
                onCheckedChange={(v) =>
                  setPolicies({ ...policies, block_enabled: v })
                }
              />
              <span className="text-sm">
                Bloquear automáticamente por inasistencias
              </span>
            </label>
          </CardContent>
        </Card>
      </div>
    </form>
  );
}

export default function SettingsPage() {
  return (
    <OwnerOnly>
      <Settings />
    </OwnerOnly>
  );
}
