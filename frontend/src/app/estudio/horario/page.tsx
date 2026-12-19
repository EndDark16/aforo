"use client";

import { useQuery } from "@tanstack/react-query";
import { CalendarPlus, Plus } from "lucide-react";
import { useState } from "react";

import { StatusBadge } from "@/components/status-badge";
import { OwnerOnly } from "@/components/staff/owner-only";
import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
} from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { useAction } from "@/hooks/use-action";
import { api } from "@/lib/api";
import { WEEKDAYS, formatClock } from "@/lib/format";
import { qk } from "@/lib/queries";
import type {
  ClassType,
  GenerateResult,
  Member,
  Page,
  Template,
} from "@/lib/types";

const NO_COACH = "none";

function ClassTypeDialog() {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({
    name: "",
    default_capacity: "12",
    duration_min: "50",
    color: "#c4502f",
  });
  const create = useAction({
    run: () =>
      api<ClassType>("/v1/class-types", {
        method: "POST",
        body: {
          name: form.name.trim(),
          default_capacity: Number(form.default_capacity),
          duration_min: Number(form.duration_min),
          color: form.color,
        },
      }),
    success: "Tipo de clase creado.",
    invalidate: [qk.classTypes, qk.sessions],
    onSuccess: () => setOpen(false),
  });
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm">
          <Plus className="size-4" aria-hidden /> Tipo de clase
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Nuevo tipo de clase</DialogTitle>
        </DialogHeader>
        <form
          id="type-form"
          className="grid grid-cols-1 gap-4 sm:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault();
            create.mutate();
          }}
        >
          <div className="space-y-1.5 sm:col-span-2">
            <Label htmlFor="type-name">Nombre</Label>
            <Input
              id="type-name"
              required
              minLength={2}
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="type-capacity">Cupo por defecto</Label>
            <Input
              id="type-capacity"
              type="number"
              min={1}
              max={500}
              required
              value={form.default_capacity}
              onChange={(e) =>
                setForm({ ...form, default_capacity: e.target.value })
              }
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="type-duration">Duración (minutos)</Label>
            <Input
              id="type-duration"
              type="number"
              min={15}
              max={240}
              required
              value={form.duration_min}
              onChange={(e) =>
                setForm({ ...form, duration_min: e.target.value })
              }
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="type-color">Color</Label>
            <Input
              id="type-color"
              type="color"
              value={form.color}
              onChange={(e) => setForm({ ...form, color: e.target.value })}
            />
          </div>
        </form>
        <DialogFooter>
          <Button type="submit" form="type-form" disabled={create.isPending}>
            Crear
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function TemplateDialog({
  types,
  coaches,
}: {
  types: ClassType[];
  coaches: Member[];
}) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({
    class_type_id: "",
    weekday: "0",
    start_time: "07:00",
    coach_id: NO_COACH,
    capacity: "",
  });
  const create = useAction({
    run: () =>
      api<Template>("/v1/schedule-templates", {
        method: "POST",
        body: {
          class_type_id: form.class_type_id,
          weekday: Number(form.weekday),
          start_time: form.start_time,
          coach_id: form.coach_id === NO_COACH ? null : form.coach_id,
          capacity: form.capacity ? Number(form.capacity) : null,
        },
      }),
    success: "Horario agregado. Genera las clases para publicarlo.",
    invalidate: [qk.templates],
    onSuccess: () => setOpen(false),
  });
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm" disabled={types.length === 0}>
          <Plus className="size-4" aria-hidden /> Horario
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Nuevo horario semanal</DialogTitle>
        </DialogHeader>
        <form
          id="template-form"
          className="grid grid-cols-1 gap-4 sm:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (form.class_type_id) create.mutate();
          }}
        >
          <div className="space-y-1.5 sm:col-span-2">
            <Label htmlFor="tpl-type">Clase</Label>
            <Select
              value={form.class_type_id}
              onValueChange={(v) => setForm({ ...form, class_type_id: v })}
            >
              <SelectTrigger id="tpl-type" className="w-full">
                <SelectValue placeholder="Elige el tipo de clase" />
              </SelectTrigger>
              <SelectContent>
                {types.map((t) => (
                  <SelectItem key={t.id} value={t.id}>
                    {t.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="tpl-day">Día</Label>
            <Select
              value={form.weekday}
              onValueChange={(v) => setForm({ ...form, weekday: v })}
            >
              <SelectTrigger id="tpl-day" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {WEEKDAYS.map((d, i) => (
                  <SelectItem key={d} value={String(i)}>
                    {d}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="tpl-time">Hora de inicio</Label>
            <Input
              id="tpl-time"
              type="time"
              required
              value={form.start_time}
              onChange={(e) => setForm({ ...form, start_time: e.target.value })}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="tpl-coach">Coach</Label>
            <Select
              value={form.coach_id}
              onValueChange={(v) => setForm({ ...form, coach_id: v })}
            >
              <SelectTrigger id="tpl-coach" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={NO_COACH}>Sin asignar</SelectItem>
                {coaches.map((c) => (
                  <SelectItem key={c.user_id} value={c.user_id}>
                    {c.full_name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="tpl-capacity">Cupo (opcional)</Label>
            <Input
              id="tpl-capacity"
              type="number"
              min={1}
              max={500}
              placeholder="Por defecto"
              value={form.capacity}
              onChange={(e) => setForm({ ...form, capacity: e.target.value })}
            />
          </div>
        </form>
        <DialogFooter>
          <Button
            type="submit"
            form="template-form"
            disabled={!form.class_type_id || create.isPending}
          >
            Agregar
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Catalog() {
  const types = useQuery({
    queryKey: qk.classTypes,
    queryFn: () =>
      api<ClassType[]>("/v1/class-types", {
        query: { include_inactive: true },
      }),
  });
  const templates = useQuery({
    queryKey: qk.templates,
    queryFn: () => api<Template[]>("/v1/schedule-templates"),
  });
  const coaches = useQuery({
    queryKey: qk.coaches,
    queryFn: () => api<Page<Member>>("/v1/coaches"),
  });
  const [weeks, setWeeks] = useState("4");
  // What the button would create right now, asked with a dry run so it never guesses (audit I14).
  const preview = useQuery({
    queryKey: [...qk.sessions, "preview", weeks, templates.data],
    queryFn: () =>
      api<GenerateResult>("/v1/schedule/generate", {
        method: "POST",
        body: { weeks: Number(weeks), dry_run: true },
      }),
    enabled: templates.isSuccess,
  });
  const toCreate = preview.data?.created;

  const generate = useAction({
    run: () =>
      api<GenerateResult>("/v1/schedule/generate", {
        method: "POST",
        body: { weeks: Number(weeks) },
      }),
    success: (r) =>
      `Se crearon ${r.created} clases (${r.skipped_existing} ya existían).`,
    invalidate: [qk.sessions],
  });
  const toggleTemplate = useAction({
    run: (t: Template) =>
      api<Template>(`/v1/schedule-templates/${t.id}`, {
        method: "PATCH",
        body: { active: !t.active },
      }),
    invalidate: [qk.templates],
  });
  const toggleType = useAction({
    run: (t: ClassType) =>
      api<ClassType>(`/v1/class-types/${t.id}`, {
        method: "PATCH",
        body: { active: !t.active },
      }),
    invalidate: [qk.classTypes, qk.sessions],
  });

  if (types.isPending || templates.isPending) return <LoadingRows />;
  if (types.isError)
    return (
      <ErrorState error={types.error} onRetry={() => void types.refetch()} />
    );
  if (templates.isError)
    return (
      <ErrorState
        error={templates.error}
        onRetry={() => void templates.refetch()}
      />
    );
  const activeTypes = types.data.filter((t) => t.active);
  const coachList = (coaches.data?.items ?? []).filter((c) => c.active);

  return (
    <>
      <PageHeader
        title="Horario"
        description="Tipos de clase y horario semanal. Las clases se generan a partir del horario."
      />
      <Card className="mb-6">
        <CardHeader>
          <CardTitle>Publicar clases</CardTitle>
          <CardDescription>
            Crea las clases de las próximas semanas según el horario activo.
            Puedes repetirlo sin duplicar.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap items-end gap-3">
          <div className="space-y-1.5">
            <Label htmlFor="weeks">Semanas</Label>
            <Select value={weeks} onValueChange={setWeeks}>
              <SelectTrigger id="weeks" className="w-32">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {[1, 2, 3, 4, 5, 6, 7, 8].map((w) => (
                  <SelectItem key={w} value={String(w)}>
                    {w} {w === 1 ? "semana" : "semanas"}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <Button
            onClick={() => generate.mutate()}
            disabled={generate.isPending || toCreate === 0}
          >
            <CalendarPlus className="size-4" aria-hidden />
            {toCreate === undefined
              ? "Generar clases"
              : toCreate === 0
                ? "Todo está publicado"
                : `Generar ${toCreate} ${toCreate === 1 ? "clase" : "clases"}`}
          </Button>
          {preview.data && preview.data.skipped_existing > 0 ? (
            <p className="text-sm text-muted-foreground">
              {preview.data.skipped_existing} ya estaban publicadas.
            </p>
          ) : null}
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Tipos de clase</CardTitle>
            <ClassTypeDialog />
          </CardHeader>
          <CardContent className="space-y-2">
            {types.data.length === 0 ? (
              <EmptyState title="Crea tu primer tipo de clase.">
                Usa «Tipo de clase»: nombre, cupo y duración.
              </EmptyState>
            ) : null}
            {types.data.map((t) => (
              <div
                key={t.id}
                className="flex items-center gap-3 rounded-lg border p-2"
              >
                <span
                  className="size-3 rounded-full"
                  style={{ backgroundColor: t.color }}
                  aria-hidden
                />
                <div className="min-w-0 flex-1">
                  <p className="font-medium break-words">{t.name}</p>
                  <p className="text-xs text-muted-foreground">
                    {t.default_capacity} cupos · {t.duration_min} min
                  </p>
                </div>
                <Switch
                  checked={t.active}
                  onCheckedChange={() => toggleType.mutate(t)}
                  aria-label={`${t.name} activa`}
                />
              </div>
            ))}
          </CardContent>
        </Card>
        <Card className="xl:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Horario semanal</CardTitle>
            <TemplateDialog types={activeTypes} coaches={coachList} />
          </CardHeader>
          <CardContent>
            {templates.data.length === 0 ? (
              <EmptyState title="Aún no hay horarios.">
                Agrega uno con «Horario» y luego publica las clases arriba.
              </EmptyState>
            ) : (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {WEEKDAYS.map((day, wd) => {
                  const rows = templates.data
                    .filter((t) => t.weekday === wd)
                    .sort((a, b) => a.start_time.localeCompare(b.start_time));
                  return (
                    <section key={day} aria-labelledby={`day-${wd}`}>
                      <h3
                        id={`day-${wd}`}
                        className="mb-1 text-sm font-semibold"
                      >
                        {day}
                      </h3>
                      {rows.length === 0 ? (
                        <p className="text-sm text-muted-foreground">
                          Sin clases
                        </p>
                      ) : (
                        <ul className="space-y-1">
                          {rows.map((t) => (
                            <li
                              key={t.id}
                              data-testid="template-row"
                              className="flex items-start gap-2 text-sm"
                            >
                              <span className="w-[4.75rem] shrink-0 whitespace-nowrap tabular-nums">
                                {formatClock(t.start_time)}
                              </span>
                              <span
                                className="mt-1.5 size-2 shrink-0 rounded-full"
                                style={{
                                  backgroundColor: t.color ?? undefined,
                                }}
                                aria-hidden
                              />
                              <span className="min-w-0 flex-1 break-words">
                                {t.class_name}{" "}
                                <span className="text-muted-foreground">
                                  · {t.coach_name ?? "sin coach"} · {t.capacity}{" "}
                                  {t.capacity === 1 ? "cupo" : "cupos"}
                                </span>
                              </span>
                              {!t.active ? (
                                <StatusBadge kind="template" status="paused" />
                              ) : null}
                              <Switch
                                checked={t.active}
                                onCheckedChange={() => toggleTemplate.mutate(t)}
                                aria-label={`${t.class_name} ${day} ${formatClock(t.start_time)} activa`}
                              />
                            </li>
                          ))}
                        </ul>
                      )}
                    </section>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}

export default function CatalogPage() {
  return (
    <OwnerOnly>
      <Catalog />
    </OwnerOnly>
  );
}
