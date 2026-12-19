"use client";

import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { MyBooking } from "@/lib/types";

interface HistoryPage {
  items: MyBooking[];
  next_cursor: string | null;
}

/**
 * The first page of history comes with the bookings; this fetches the next ones on request
 * (audit I8). Key it by the first cursor so a refetch of the first page starts over.
 */
export function MoreHistory({
  url,
  cursor,
  render,
}: {
  url: string;
  cursor: string | null | undefined;
  render: (items: MyBooking[]) => ReactNode;
}) {
  const [items, setItems] = useState<MyBooking[]>([]);
  const [next, setNext] = useState(cursor ?? null);
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(false);

  const load = async () => {
    if (!next) return;
    setLoading(true);
    setFailed(false);
    try {
      const page = await api<HistoryPage>(url, {
        query: { cursor: next },
      });
      setItems((current) => [...current, ...page.items]);
      setNext(page.next_cursor);
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      {render(items)}
      {next ? (
        <div className="pt-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => void load()}
            disabled={loading}
          >
            {loading ? "Cargando…" : "Ver más"}
          </Button>
          {failed ? (
            <p className="mt-1 text-sm text-destructive" role="alert">
              No se pudo cargar más historial. Intenta de nuevo.
            </p>
          ) : null}
        </div>
      ) : null}
    </>
  );
}
