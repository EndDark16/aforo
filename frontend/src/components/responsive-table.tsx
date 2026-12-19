"use client";

import type { ReactNode } from "react";

import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useMediaQuery } from "@/hooks/use-media-query";
import { cn } from "@/lib/utils";

export interface Column<T> {
  header: string;
  cell: (row: T) => ReactNode;
  /** Classes for the header and cells of the table (from 640 px up). */
  className?: string;
  /**
   * Where the column goes in the card shown below 640 px: `title` (first line, bold), `value`
   * (right of the title, e.g. an amount), `meta` (small lines under the title, the default) or
   * `hidden`.
   */
  card?: "title" | "value" | "meta" | "hidden";
  /** What the card shows, when the cell alone would need its header to make sense. */
  cardCell?: (row: T) => ReactNode;
}

/**
 * A table on tablets and computers, a list of cards on phones: below 640 px no table is cut and
 * nothing scrolls sideways (audit C5). Only one of the two is in the page at a time.
 */
export function ResponsiveTable<T>({
  rows,
  rowKey,
  columns,
  label,
  layout = "auto",
  inset = true,
  rowClassName,
}: {
  rows: T[];
  rowKey: (row: T) => string;
  columns: Column<T>[];
  /** Accessible name of the table or list. */
  label: string;
  /** `cards` always shows the list, for tables that live in a narrow column. */
  layout?: "auto" | "cards";
  /** Pads the cards, for lists drawn inside a bordered box; off inside an already padded card. */
  inset?: boolean;
  /** Classes for each row or card, e.g. `relative` for a row that is one big link. */
  rowClassName?: string;
}) {
  const phone = useMediaQuery("(max-width: 639px)");
  if (phone || layout === "cards") {
    const title = columns.filter((c) => c.card === "title");
    const value = columns.filter((c) => c.card === "value");
    const meta = columns.filter((c) => (c.card ?? "meta") === "meta");
    return (
      <ul aria-label={label} className="divide-y">
        {rows.map((row) => (
          <li
            key={rowKey(row)}
            className={cn("py-3 text-sm", inset && "px-4", rowClassName)}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0 font-medium break-words">
                {title.map((c) => (
                  <div key={c.header}>{(c.cardCell ?? c.cell)(row)}</div>
                ))}
              </div>
              {value.length > 0 ? (
                <div className="shrink-0 text-right font-medium tabular-nums">
                  {value.map((c) => (
                    <div key={c.header}>{(c.cardCell ?? c.cell)(row)}</div>
                  ))}
                </div>
              ) : null}
            </div>
            {meta.length > 0 ? (
              <dl className="mt-1 space-y-0.5 text-muted-foreground">
                {meta.map((c) => (
                  <div key={c.header} className="flex gap-1.5">
                    <dt className="sr-only">{c.header}</dt>
                    <dd className="min-w-0 break-words">
                      {(c.cardCell ?? c.cell)(row)}
                    </dd>
                  </div>
                ))}
              </dl>
            ) : null}
          </li>
        ))}
      </ul>
    );
  }
  return (
    <Table aria-label={label}>
      <TableHeader>
        <TableRow>
          {columns.map((c) => (
            <TableHead key={c.header} className={c.className}>
              {c.header}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row) => (
          <TableRow key={rowKey(row)} className={rowClassName}>
            {columns.map((c) => (
              <TableCell key={c.header} className={cn(c.className)}>
                {c.cell(row)}
              </TableCell>
            ))}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
