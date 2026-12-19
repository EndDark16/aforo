"use client";

import { useQuery } from "@tanstack/react-query";
import { Copy } from "lucide-react";
import { useEffect, useState } from "react";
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

interface Field {
  key: NumericPolicy;
  label: string;
  unit: string;
  min: number;
  max: number;
  help: string;
}

// The three that only matter while automatic blocking is on, shown under its switch (audit I16).
const BLOCK_KEYS: NumericPolicy[] = [
  "no_show_limit",
  "no_show_window_days",
  "block_days",
];

const FIELDS: Field[] = [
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
    max: 72,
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

function PolicyInput({
  field,
  value,
  disabled,
  onChange,
}: {
  field: Field;
  value: number | undefined;
  disabled?: boolean;
  onChange: (value: number) => void;
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={field.key}>{field.label}</Label>
      <div className="flex items-center gap-2">
        <Input
          id={field.key}
          type="number"
          className="w-28"
          min={field.min}
          max={field.max}
          required
          disabled={disabled}
          value={value ?? ""}
          onChange={(e) => onChange(Number(e.target.value))}
        />
        <span className="text-sm text-muted-foreground">{field.unit}</span>
      </div>
      <p className="text-xs text-muted-foreground">{field.help}</p>
    </div>
  );
}

const sameValues = (a: object, b: object) =>
  JSON.stringify(Object.entries(a).sort()) ===
  JSON.stringify(Object.entries(b).sort());

/**
 * Leaving with unsaved changes asks first: closing or reloading the tab through the browser's own
 * prompt, and links inside the app through a confirmation (audit I16).
 */
function useLeaveGuard(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return;
    const onUnload = (event: BeforeUnloadEvent) => {
      event.preventDefault();
    };
    const onClick = (event: MouseEvent) => {
      const link = (event.target as Element | null)?.closest?.("a[href]");
      if (!link || link.getAttribute("target") === "_blank") return;
      if (
        !window.confirm("Tienes cambios sin guardar. ¿Salir sin guardarlos?")
      ) {
        event.preventDefault();
        event.stopPropagation();
      }
    };
    window.addEventListener("beforeunload", onUnload);
    document.addEventListener("click", onClick, true);
    return () => {
      window.removeEventListener("beforeunload", onUnload);
      document.removeEventListener("click", onClick, true);
    };
  }, [dirty]);
}

function SettingsForm({ studio }: { studio: Studio }) {
  const { refreshMe } = useAuth();
  const [name, setName] = useState(studio.name);
  const [policies, setPolicies] = useState<Partial<Policies>>(studio.policies);
  const dirty = name !== studio.name || !sameValues(policies, studio.policies);
  useLeaveGuard(dirty);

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
  const discard = () => {
    setName(studio.name);
    setPolicies(studio.policies);
  };
  const set = (key: NumericPolicy) => (value: number) =>
    setPolicies({ ...policies, [key]: value });
  const blocking = policies.block_enabled ?? true;

  const link =
    typeof window === "undefined"
      ? `/e/${studio.slug}`
      : `${window.location.origin}/e/${studio.slug}`;

  return (
    <form
      className={dirty ? "pb-20" : undefined}
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <PageHeader title="Ajustes" />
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
                      .then(() => toast.success("Enlace copiado."))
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
            {FIELDS.filter((f) => !BLOCK_KEYS.includes(f.key)).map((f) => (
              <PolicyInput
                key={f.key}
                field={f}
                value={policies[f.key]}
                onChange={set(f.key)}
              />
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Inasistencias</CardTitle>
            <CardDescription>
              Quien falta varias veces sin cancelar puede quedar sin reservar
              unos días.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            <label className="flex items-center gap-3">
              <Switch
                checked={blocking}
                onCheckedChange={(v) =>
                  setPolicies({ ...policies, block_enabled: v })
                }
              />
              <span className="text-sm font-medium">
                Bloquear automáticamente por inasistencias
              </span>
            </label>
            <fieldset
              disabled={!blocking}
              aria-label="Reglas del bloqueo"
              className="grid grid-cols-1 gap-5 disabled:opacity-60 sm:grid-cols-2"
            >
              {FIELDS.filter((f) => BLOCK_KEYS.includes(f.key)).map((f) => (
                <PolicyInput
                  key={f.key}
                  field={f}
                  value={policies[f.key]}
                  disabled={!blocking}
                  onChange={set(f.key)}
                />
              ))}
            </fieldset>
          </CardContent>
        </Card>
      </div>
      {dirty ? (
        <div
          role="region"
          aria-label="Cambios sin guardar"
          className="fixed inset-x-0 bottom-[calc(4.25rem+env(safe-area-inset-bottom))] z-30 px-4 lg:bottom-4 lg:left-auto lg:right-8"
        >
          <div className="mx-auto flex max-w-xl flex-wrap items-center gap-3 rounded-xl border bg-card p-3 shadow-lg">
            <p className="min-w-0 flex-1 text-sm font-medium">
              Tienes cambios sin guardar
            </p>
            <Button type="button" variant="outline" onClick={discard}>
              Descartar
            </Button>
            <Button type="submit" disabled={save.isPending}>
              {save.isPending ? "Guardando…" : "Guardar"}
            </Button>
          </div>
        </div>
      ) : null}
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
