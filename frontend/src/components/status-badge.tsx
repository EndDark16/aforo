import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * Every state shown in the app, in one place, with a semantic color.
 *
 * - success (green): it went well or is in force — Confirmada, Asistió, Activo.
 * - warning (amber): needs attention soon — En espera, Por vencer, cupo ofrecido.
 * - neutral (gray): finished or no longer in play — Cancelada, Usado, Vencido.
 * - danger (red): a problem — No asistió, Bloqueado, Error.
 *
 * The brand red is reserved for primary actions, never for a state. All pairs meet WCAG AA
 * contrast (4.5:1) for small text.
 */
export type Tone = "success" | "warning" | "neutral" | "danger" | "info";

const TONES: Record<Tone, string> = {
  success:
    "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-200",
  warning:
    "border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200",
  neutral:
    "border-stone-200 bg-stone-100 text-stone-700 dark:border-stone-700 dark:bg-stone-800 dark:text-stone-200",
  danger:
    "border-red-200 bg-red-50 text-red-800 dark:border-red-800 dark:bg-red-950 dark:text-red-200",
  info: "border-sky-200 bg-sky-50 text-sky-900 dark:border-sky-800 dark:bg-sky-950 dark:text-sky-200",
};

type State = readonly [label: string, tone: Tone];

export const STATES = {
  booking: {
    confirmed: ["Confirmada", "success"],
    attended: ["Asistió", "success"],
    no_show: ["No asistió", "danger"],
    cancelled: ["Cancelada", "neutral"],
    cancelled_late: ["Cancelada tarde", "neutral"],
    cancelled_by_studio: ["Cancelada por el estudio", "neutral"],
  },
  waitlist: {
    waiting: ["En espera", "warning"],
    offered: ["Cupo para ti", "warning"],
    accepted: ["Aceptado", "success"],
    expired: ["Oferta vencida", "neutral"],
    left: ["Salió de la lista", "neutral"],
  },
  session: {
    scheduled: ["Programada", "info"],
    completed: ["Terminada", "neutral"],
    cancelled: ["Cancelada", "neutral"],
    booked: ["Reservada", "success"],
    closed: ["Cerrada", "neutral"],
    not_yet: ["Aún no abre", "neutral"],
    full: ["Llena", "neutral"],
  },
  lot: {
    active: ["Activo", "success"],
    expiring: ["Por vencer", "warning"],
    used: ["Usado", "neutral"],
    expired: ["Vencido", "neutral"],
  },
  member: {
    active: ["Activo", "success"],
    blocked: ["Bloqueado", "danger"],
    inactive: ["Inactivo", "neutral"],
  },
  template: {
    active: ["Activa", "success"],
    paused: ["Pausada", "neutral"],
  },
  package: {
    active: ["A la venta", "success"],
    inactive: ["No disponible a la venta", "neutral"],
  },
} as const satisfies Record<string, Record<string, State>>;

type Kind = keyof typeof STATES;

type Props = {
  className?: string;
  /** Replaces the default label, e.g. "En espera #3" or "Bloqueada hasta el 25 dic". */
  children?: ReactNode;
} & (
  | {
      [K in Kind]: {
        kind: K;
        status: keyof (typeof STATES)[K] | (string & {});
        tone?: never;
      };
    }[Kind]
  | { kind?: never; status?: never; tone: Tone }
);

export function stateOf(kind: Kind, status: string): State {
  const table: Record<string, State> = STATES[kind];
  return table[status] ?? [status, "neutral"];
}

export function StatusBadge({ className, children, ...props }: Props) {
  const [label, tone] =
    props.kind !== undefined
      ? stateOf(props.kind, props.status as string)
      : ["", props.tone];
  return (
    <span
      data-slot="status-badge"
      data-tone={tone}
      className={cn(
        "inline-flex h-5 w-fit shrink-0 items-center justify-center gap-1 rounded-4xl border px-2 py-0.5 text-xs font-medium whitespace-nowrap [&>svg]:size-3",
        TONES[tone],
        className,
      )}
    >
      {children ?? label}
    </span>
  );
}
