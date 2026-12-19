"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ResponsiveTable } from "@/components/responsive-table";
import { OwnerOnly } from "@/components/staff/owner-only";
import { ErrorState, LoadingRows, PageHeader } from "@/components/states";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useMediaQuery } from "@/hooks/use-media-query";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  WEEKDAYS,
  formatCOP,
  formatCOPShort,
  formatHour,
  formatShortDay,
  percentChange,
} from "@/lib/format";
import { qk } from "@/lib/queries";
import type {
  ExpiringLot,
  NoShows,
  Occupancy,
  Revenue,
  Summary,
} from "@/lib/types";

const MONTHS = [
  "ene",
  "feb",
  "mar",
  "abr",
  "may",
  "jun",
  "jul",
  "ago",
  "sep",
  "oct",
  "nov",
  "dic",
];

function monthLabel(key: string): string {
  const [year, month] = key.split("-");
  return `${MONTHS[Number(month) - 1]} ${year.slice(2)}`;
}

function Stat({
  label,
  value,
  hint,
  href,
}: {
  label: string;
  value: string;
  hint?: string;
  /** The page behind the figure, for the cards that have one. */
  href?: string;
}) {
  return (
    <Card
      className={
        href ? "relative transition-colors hover:bg-accent/50" : undefined
      }
    >
      <CardHeader className="pb-1">
        <CardDescription>
          {href ? (
            <Link
              href={href}
              className="after:absolute after:inset-0 hover:underline focus-visible:outline-none focus-visible:after:rounded-xl focus-visible:after:ring-3 focus-visible:after:ring-ring/50"
            >
              {label}
            </Link>
          ) : (
            label
          )}
        </CardDescription>
        <CardTitle className="text-2xl whitespace-nowrap tabular-nums xl:text-3xl">
          {value}
        </CardTitle>
      </CardHeader>
      {hint ? (
        <CardContent className="text-xs text-muted-foreground">
          {hint}
        </CardContent>
      ) : null}
    </Card>
  );
}

/** "+12 % vs. el mismo periodo del mes pasado ($ 1.000.000)". */
function versus(
  current: number,
  previous: number,
  show: (v: number) => string,
): string {
  const change = percentChange(current, previous);
  return change
    ? `${change} vs. el mismo periodo del mes pasado (${show(previous)})`
    : "Sin datos del mes pasado para comparar";
}

function Heatmap({ data }: { data: Occupancy }) {
  const hours = [...new Set(data.cells.map((c) => c.hour))].sort(
    (a, b) => a - b,
  );
  const cell = (weekday: number, hour: number) =>
    data.cells.find((c) => c.weekday === weekday && c.hour === hour);
  if (hours.length === 0)
    return (
      <p className="text-sm text-muted-foreground">
        Aún no hay clases en las últimas 4 semanas.
      </p>
    );
  return (
    <div className="overflow-x-auto">
      <table
        className="w-full table-fixed border-separate border-spacing-0.5 text-[11px] sm:border-spacing-1 sm:text-xs"
        aria-label="Ocupación promedio por día y hora"
      >
        <thead>
          <tr>
            <th className="w-12 sm:w-16" />
            {WEEKDAYS.map((d) => (
              <th
                key={d}
                scope="col"
                className="font-medium text-muted-foreground"
              >
                {d.slice(0, 3)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {hours.map((h) => (
            <tr key={h}>
              <th
                scope="row"
                className="pr-1 text-right font-medium text-muted-foreground"
              >
                {formatHour(h)}
              </th>
              {WEEKDAYS.map((_, wd) => {
                const c = cell(wd, h);
                const pct = c ? Math.round(c.occupancy * 100) : null;
                return (
                  <td
                    key={wd}
                    className="h-9 rounded-md text-center font-medium tabular-nums"
                    style={{
                      backgroundColor: c
                        ? // Capped so the dark figures stay readable on every cell (audit I13).
                          `color-mix(in oklch, var(--primary) ${Math.min(70, Math.max(8, Math.round((pct ?? 0) * 0.7)))}%, var(--card))`
                        : "var(--muted)",
                      color: "var(--foreground)",
                    }}
                    title={c ? `${pct}% en ${c.sessions} clases` : "Sin clases"}
                  >
                    {pct !== null ? `${pct}%` : ""}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Dashboard() {
  const { timezone } = useAuth();
  const summary = useQuery({
    queryKey: [...qk.reports, "summary"],
    queryFn: () => api<Summary>("/v1/reports/summary"),
  });
  const occupancy = useQuery({
    queryKey: [...qk.reports, "occupancy"],
    queryFn: () => api<Occupancy>("/v1/reports/occupancy"),
  });
  // Charts skip their entry animation for people who ask the system for less motion.
  const calm = useMediaQuery("(prefers-reduced-motion: reduce)");
  const revenue = useQuery({
    queryKey: [...qk.reports, "revenue"],
    queryFn: () => api<Revenue>("/v1/reports/revenue"),
  });
  const noShows = useQuery({
    queryKey: [...qk.reports, "no-shows"],
    queryFn: () => api<NoShows>("/v1/reports/no-shows"),
  });
  const expiring = useQuery({
    queryKey: [...qk.reports, "expiring"],
    queryFn: () => api<ExpiringLot[]>("/v1/reports/expiring-credits"),
  });

  if (summary.isPending) return <LoadingRows rows={6} />;
  if (summary.isError)
    return (
      <ErrorState
        error={summary.error}
        onRetry={() => void summary.refetch()}
      />
    );
  const s = summary.data;

  return (
    <>
      <PageHeader
        title="Panel"
        description="Cómo va tu estudio hoy y este mes."
      />
      {/* Six figures in rows of two or three, never a half-empty row (audit I13). */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        <Stat
          label="Ingresos del mes"
          value={formatCOP(s.revenue_month_cop)}
          hint={`${s.sales_month} ventas · ${versus(s.revenue_month_cop, s.revenue_prev_month_cop ?? 0, formatCOP)}`}
        />
        <Stat
          label="Ocupación del mes"
          value={`${Math.round((s.occupancy_month ?? 0) * 100)}%`}
          hint={versus(
            s.occupancy_month ?? 0,
            s.occupancy_prev_month ?? 0,
            (v) => `${Math.round(v * 100)}%`,
          )}
        />
        <Stat
          label="Clases hoy"
          value={String(s.sessions_today)}
          hint={`${s.bookings_today} reservas`}
          href="/estudio"
        />
        <Stat
          label="Clientes con créditos"
          value={`${s.clients_with_credits}/${s.clients_total}`}
          href="/estudio/clientes"
        />
        <Stat label="Inasistencias (30 días)" value={String(s.no_shows_30d)} />
        <Stat label="Personas en espera" value={String(s.waitlist_active)} />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Ocupación promedio</CardTitle>
            <CardDescription>
              Últimas 4 semanas, por día y hora.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {occupancy.data ? (
              <Heatmap data={occupancy.data} />
            ) : (
              <LoadingRows rows={2} />
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Ingresos por mes</CardTitle>
            <CardDescription>Últimos 12 meses.</CardDescription>
          </CardHeader>
          <CardContent className="h-64">
            {revenue.data ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={revenue.data.months.map((m) => ({
                    ...m,
                    label: monthLabel(m.month),
                  }))}
                >
                  <CartesianGrid vertical={false} strokeDasharray="3 3" />
                  <XAxis
                    dataKey="label"
                    tickLine={false}
                    axisLine={false}
                    fontSize={11}
                  />
                  <YAxis
                    tickLine={false}
                    axisLine={false}
                    fontSize={11}
                    width={64}
                    tickFormatter={(v: number) => formatCOPShort(v)}
                  />
                  <Tooltip
                    formatter={(v) => formatCOP(Number(v))}
                    labelClassName="font-medium"
                  />
                  <Bar
                    dataKey="amount_cop"
                    name="Ingresos"
                    fill="var(--chart-1)"
                    radius={[4, 4, 0, 0]}
                    isAnimationActive={!calm}
                  />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <LoadingRows rows={2} />
            )}
          </CardContent>
        </Card>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Ventas del mes por paquete</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {(revenue.data?.current_month_by_package ?? []).map((p) => (
              <div key={p.package_id} className="flex justify-between">
                <span>
                  {p.name}{" "}
                  <span className="text-muted-foreground">×{p.sales}</span>
                </span>
                <span className="font-medium tabular-nums">
                  {formatCOP(p.amount_cop)}
                </span>
              </div>
            ))}
            {revenue.data?.current_month_by_package.length === 0 ? (
              <p className="text-muted-foreground">Sin ventas este mes.</p>
            ) : null}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Inasistencias (30 días)</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {(noShows.data?.by_client ?? []).slice(0, 6).map((c) => (
              <div key={c.client_id} className="flex justify-between gap-2">
                <Link
                  href={`/estudio/clientes/${c.client_id}`}
                  className="truncate text-primary hover:underline"
                >
                  {c.full_name}
                </Link>
                <span className="tabular-nums">
                  {c.no_shows}
                  {c.blocked_until && new Date(c.blocked_until) > new Date()
                    ? " · bloqueado"
                    : ""}
                </span>
              </div>
            ))}
            {noShows.data?.by_client.length === 0 ? (
              <p className="text-muted-foreground">Sin inasistencias. ¡Bien!</p>
            ) : null}
            {(noShows.data?.by_class ?? []).length > 0 ? (
              <p className="pt-2 text-xs text-muted-foreground">
                Por clase:{" "}
                {noShows.data?.by_class
                  .map(
                    (c) =>
                      `${c.name} ${Math.round((c.no_shows / Math.max(1, c.total)) * 100)}%`,
                  )
                  .join(" · ")}
              </p>
            ) : null}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Créditos por vencer (7 días)</CardTitle>
            <CardDescription>Buen momento para escribirles.</CardDescription>
          </CardHeader>
          <CardContent>
            {(expiring.data ?? []).length === 0 ? (
              <p className="text-sm text-muted-foreground">
                Nadie tiene créditos por vencer.
              </p>
            ) : (
              <ResponsiveTable
                label="Créditos por vencer"
                layout="cards"
                inset={false}
                rows={(expiring.data ?? []).slice(0, 8)}
                rowKey={(l) => l.lot_id}
                columns={[
                  {
                    header: "Cliente",
                    card: "title",
                    cell: (l) => l.full_name,
                  },
                  {
                    header: "Créditos",
                    className: "text-right tabular-nums",
                    card: "value",
                    cell: (l) => l.remaining,
                    cardCell: (l) =>
                      `${l.remaining} ${l.remaining === 1 ? "crédito" : "créditos"}`,
                  },
                  {
                    header: "Vence",
                    className: "text-right whitespace-nowrap",
                    cell: (l) => formatShortDay(l.expires_at, timezone),
                    cardCell: (l) =>
                      `Vence el ${formatShortDay(l.expires_at, timezone)}`,
                  },
                ]}
              />
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}

export default function DashboardPage() {
  return (
    <OwnerOnly>
      <Dashboard />
    </OwnerOnly>
  );
}
