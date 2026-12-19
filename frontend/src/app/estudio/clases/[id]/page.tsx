"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Check, Phone, X } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";

import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
} from "@/components/states";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { StatusBadge } from "@/components/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAction } from "@/hooks/use-action";
import { useNow } from "@/hooks/use-now";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { capitalize, formatDay, formatPhone, formatTime } from "@/lib/format";
import { qk } from "@/lib/queries";
import type {
  AttendanceResult,
  ClassSession,
  Roster,
  SessionCancelResult,
} from "@/lib/types";
import { cn } from "@/lib/utils";

type Mark = "attended" | "no_show";
const MARKABLE = new Set(["confirmed", "attended", "no_show"]);
const OPENS_BEFORE_MS = 60 * 60 * 1000;

function CapacityForm({
  sessionId,
  capacity,
  minimum,
}: {
  sessionId: string;
  capacity: number;
  minimum: number;
}) {
  const [value, setValue] = useState(String(capacity));
  const resize = useAction({
    run: (next: number) =>
      api<ClassSession>(`/v1/sessions/${sessionId}`, {
        method: "PATCH",
        body: { capacity: next },
      }),
    success: "Cupo actualizado.",
    invalidate: [qk.session(sessionId), qk.roster(sessionId), qk.sessions],
  });
  return (
    <form
      className="flex items-end gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        const next = Number.parseInt(value, 10);
        if (Number.isFinite(next) && next > 0) resize.mutate(next);
      }}
    >
      <div className="flex-1 space-y-1.5">
        <Label htmlFor="capacity">Cupo máximo</Label>
        <Input
          id="capacity"
          type="number"
          min={Math.max(1, minimum)}
          value={value}
          onChange={(e) => setValue(e.target.value)}
        />
      </div>
      <Button type="submit" variant="outline" disabled={resize.isPending}>
        Guardar
      </Button>
    </form>
  );
}

export default function RosterPage() {
  const { id } = useParams<{ id: string }>();
  const { timezone, role } = useAuth();
  const session = useQuery({
    queryKey: qk.session(id),
    queryFn: () => api<ClassSession>(`/v1/sessions/${id}`),
  });
  const roster = useQuery({
    queryKey: qk.roster(id),
    queryFn: () => api<Roster>(`/v1/sessions/${id}/roster`),
  });
  const [marks, setMarks] = useState<Record<string, Mark>>({});
  const now = useNow();

  const invalidate = [qk.session(id), qk.roster(id), qk.sessions];
  // Everyone with a confirmed seat counts as there until staff mark who missed (audit I6).
  const effective = (b: Roster["bookings"][number]): Mark =>
    marks[b.id] ?? (b.status === "no_show" ? "no_show" : "attended");
  const toSave = (roster.data?.bookings ?? []).filter(
    (b) => MARKABLE.has(b.status) && effective(b) !== b.status,
  );
  const save = useAction({
    run: () =>
      api<AttendanceResult>(`/v1/sessions/${id}/attendance`, {
        method: "POST",
        body: Object.fromEntries(toSave.map((b) => [b.id, effective(b)])),
      }),
    success: (r) =>
      r.clients_blocked.length > 0
        ? `Asistencia guardada. ${r.clients_blocked.length} cliente(s) quedaron bloqueados por inasistencias.`
        : "Asistencia guardada.",
    invalidate,
    onSuccess: () => setMarks({}),
  });
  const cancel = useAction({
    run: () =>
      api<SessionCancelResult>(`/v1/sessions/${id}/cancel`, { method: "POST" }),
    success: (r) =>
      `Clase cancelada. Se devolvieron ${r.bookings_cancelled} créditos y se avisó a ${r.waitlist_expired} personas en espera.`,
    invalidate,
  });

  if (session.isPending || roster.isPending) return <LoadingRows />;
  if (session.isError)
    return (
      <ErrorState
        error={session.error}
        onRetry={() => void session.refetch()}
      />
    );
  if (roster.isError)
    return (
      <ErrorState error={roster.error} onRetry={() => void roster.refetch()} />
    );

  const s = session.data;
  const open = s.status === "scheduled";
  const canMark =
    open && now >= new Date(s.starts_at).getTime() - OPENS_BEFORE_MS;
  const markable = roster.data.bookings.filter((b) => MARKABLE.has(b.status));
  const others = roster.data.bookings.filter((b) => !MARKABLE.has(b.status));
  const activeWaitlist = roster.data.waitlist.filter(
    (w) => w.status === "waiting" || w.status === "offered",
  );
  const pending = toSave.length;
  const missed = markable.filter((b) => effective(b) === "no_show").length;

  return (
    <>
      <Button variant="ghost" size="sm" asChild className="mb-2">
        <Link href="/estudio">
          <ArrowLeft className="size-4" aria-hidden />
          Clases
        </Link>
      </Button>
      <PageHeader
        title={s.class_name}
        description={`${capitalize(formatDay(s.starts_at, timezone))} · ${formatTime(s.starts_at, timezone)} – ${formatTime(s.ends_at, timezone)}${s.coach_name ? ` · ${s.coach_name}` : ""}`}
        actions={
          <div className="flex items-center gap-2">
            <StatusBadge kind="session" status={s.status} />
            <Badge variant="outline">
              {s.booked_count}/{s.capacity} cupos
            </Badge>
          </div>
        }
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Asistencia</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {open && !canMark ? (
              <p className="text-sm text-muted-foreground">
                La asistencia se habilita una hora antes de la clase.
              </p>
            ) : open && markable.length > 0 ? (
              <p className="text-sm text-muted-foreground">
                Todos cuentan como presentes. Toca «No asistió» solo para quien
                faltó.
              </p>
            ) : null}
            {markable.length === 0 ? (
              <EmptyState title="No hay reservas confirmadas.">
                Los clientes aparecen aquí en cuanto reservan.
              </EmptyState>
            ) : null}
            {markable.map((b) => {
              // Before attendance opens nothing is marked yet, not even the default.
              const current =
                canMark || b.status !== "confirmed" ? effective(b) : null;
              const phone = b.client_phone ? formatPhone(b.client_phone) : null;
              return (
                <div
                  key={b.id}
                  className="flex flex-col gap-3 rounded-lg border p-3 sm:flex-row sm:items-center"
                  data-testid="roster-row"
                >
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">{b.client_name}</p>
                    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
                      {phone ? (
                        <a
                          href={phone.href}
                          className="inline-flex items-center gap-1 whitespace-nowrap underline-offset-4 hover:text-foreground hover:underline"
                          aria-label={`Llamar a ${b.client_name}: ${phone.label}`}
                        >
                          <Phone className="size-3" aria-hidden />
                          {phone.label}
                        </a>
                      ) : null}
                      {b.source === "waitlist" ? (
                        <StatusBadge tone="info">
                          Desde lista de espera
                        </StatusBadge>
                      ) : null}
                    </p>
                  </div>
                  <div
                    className="grid grid-cols-2 gap-1 sm:flex"
                    role="group"
                    aria-label={`Asistencia de ${b.client_name}`}
                  >
                    <Button
                      size="sm"
                      variant={current === "attended" ? "default" : "outline"}
                      disabled={!canMark}
                      aria-pressed={current === "attended"}
                      onClick={() =>
                        setMarks((m) => ({ ...m, [b.id]: "attended" }))
                      }
                    >
                      <Check className="size-4" aria-hidden /> Asistió
                    </Button>
                    <Button
                      size="sm"
                      variant={
                        current === "no_show" ? "destructive" : "outline"
                      }
                      disabled={!canMark}
                      aria-pressed={current === "no_show"}
                      onClick={() =>
                        setMarks((m) => ({ ...m, [b.id]: "no_show" }))
                      }
                    >
                      <X className="size-4" aria-hidden /> No asistió
                    </Button>
                  </div>
                </div>
              );
            })}
            {open && markable.length > 0 ? (
              // Stays in reach at the bottom of the screen, above the phone's bottom bar.
              <div className="sticky bottom-[calc(4.25rem+env(safe-area-inset-bottom))] z-20 -mx-1 pt-2 lg:bottom-4">
                <Button
                  className="w-full shadow-md"
                  size="lg"
                  disabled={!canMark || pending === 0 || save.isPending}
                  onClick={() => save.mutate()}
                >
                  {save.isPending
                    ? "Guardando…"
                    : `Guardar asistencia${pending ? ` (${pending})` : ""}`}
                </Button>
                {canMark && pending > 0 ? (
                  <p className="mt-1 text-center text-xs text-muted-foreground">
                    {markable.length - missed} asistieron · {missed} no
                    asistieron
                  </p>
                ) : null}
              </div>
            ) : null}
            {others.length > 0 ? (
              <div className="pt-4">
                <h3 className="mb-2 text-sm font-medium text-muted-foreground">
                  Canceladas
                </h3>
                <ul className="space-y-1 text-sm">
                  {others.map((b) => (
                    <li key={b.id} className="flex justify-between">
                      <span>{b.client_name}</span>
                      <StatusBadge kind="booking" status={b.status} />
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </CardContent>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Lista de espera</CardTitle>
            </CardHeader>
            <CardContent>
              {activeWaitlist.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  Nadie en espera.
                </p>
              ) : (
                <ol className="space-y-2 text-sm">
                  {activeWaitlist.map((w, i) => (
                    <li
                      key={w.id}
                      className={cn(
                        "flex justify-between gap-2",
                        w.status === "offered" &&
                          "font-medium text-amber-900 dark:text-amber-200",
                      )}
                    >
                      <span>
                        {i + 1}. {w.client_name}
                      </span>
                      <span>
                        {w.status === "offered" ? "Cupo ofrecido" : "Esperando"}
                      </span>
                    </li>
                  ))}
                </ol>
              )}
            </CardContent>
          </Card>

          {role === "owner" && open ? (
            <Card>
              <CardHeader>
                <CardTitle>Gestionar clase</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <CapacityForm
                  key={s.capacity}
                  sessionId={id}
                  capacity={s.capacity}
                  minimum={s.booked_count}
                />
                <AlertDialog>
                  <AlertDialogTrigger asChild>
                    <Button variant="destructive" className="w-full">
                      Cancelar clase
                    </Button>
                  </AlertDialogTrigger>
                  <AlertDialogContent>
                    <AlertDialogHeader>
                      <AlertDialogTitle>¿Cancelar esta clase?</AlertDialogTitle>
                      <AlertDialogDescription>
                        Se cancelan las {s.booked_count} reservas con devolución
                        del crédito y se avisa por correo a todos, incluida la
                        lista de espera. No se puede deshacer.
                      </AlertDialogDescription>
                    </AlertDialogHeader>
                    <AlertDialogFooter>
                      <AlertDialogCancel>Volver</AlertDialogCancel>
                      <AlertDialogAction onClick={() => cancel.mutate()}>
                        Sí, cancelar clase
                      </AlertDialogAction>
                    </AlertDialogFooter>
                  </AlertDialogContent>
                </AlertDialog>
              </CardContent>
            </Card>
          ) : null}
        </div>
      </div>
    </>
  );
}
