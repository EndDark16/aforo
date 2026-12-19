"use client";

import { useQueryClient } from "@tanstack/react-query";
import { Mail } from "lucide-react";
import { useState } from "react";

import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
} from "@/components/states";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { usePaged } from "@/hooks/use-paged";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { capitalize, formatDateTime } from "@/lib/format";
import { qk } from "@/lib/queries";
import type { Notification } from "@/lib/types";
import { cn } from "@/lib/utils";

export default function InboxPage() {
  const { timezone } = useAuth();
  const inbox = usePaged<Notification>(qk.inbox, "/v1/notifications/me");
  const queryClient = useQueryClient();
  // Opened in this visit: shown as read at once, while the list refreshes in the background.
  const [opened, setOpened] = useState<Set<string>>(() => new Set());
  const markRead = (id: string) => {
    setOpened((current) => new Set(current).add(id));
    void api<null>(`/v1/notifications/${id}/read`, { method: "POST" })
      .then(() => queryClient.invalidateQueries({ queryKey: qk.unread }))
      .catch(() => undefined);
  };

  return (
    <>
      <PageHeader
        title="Bandeja"
        description="Los correos que el estudio te ha enviado."
      />
      {inbox.isPending ? (
        <LoadingRows />
      ) : inbox.isError ? (
        <ErrorState error={inbox.error} onRetry={() => void inbox.refetch()} />
      ) : inbox.items.length === 0 ? (
        <EmptyState title="No tienes mensajes.">
          Aquí llegan las confirmaciones de reservas y compras, y los cupos que
          se liberan para ti.
        </EmptyState>
      ) : (
        <ul className="space-y-2">
          {inbox.items.map((n) => {
            const unread = n.read_at === null && !opened.has(n.id);
            return (
              <li
                key={n.id}
                data-testid="inbox-message"
                data-unread={unread || undefined}
              >
                <details
                  className={cn(
                    "group rounded-xl border bg-card p-4 open:shadow-sm",
                    unread && "border-primary/40",
                  )}
                  onToggle={(e) => {
                    if (e.currentTarget.open && unread) markRead(n.id);
                  }}
                >
                  <summary className="flex cursor-pointer list-none items-start gap-3">
                    <Mail
                      className={cn(
                        "mt-0.5 size-4 shrink-0",
                        unread ? "text-primary" : "text-muted-foreground",
                      )}
                      aria-hidden
                    />
                    <span className="min-w-0 flex-1">
                      <span
                        className={cn(
                          "block",
                          unread ? "font-semibold" : "font-normal",
                        )}
                      >
                        {n.subject}
                      </span>
                      <span className="block text-xs text-muted-foreground">
                        {capitalize(formatDateTime(n.created_at, timezone))}
                      </span>
                    </span>
                    {unread ? (
                      <StatusBadge tone="info">Nuevo</StatusBadge>
                    ) : (
                      <span className="sr-only">Leído</span>
                    )}
                  </summary>
                  <p className="mt-3 text-sm whitespace-pre-line text-muted-foreground">
                    {n.body_text}
                  </p>
                </details>
              </li>
            );
          })}
        </ul>
      )}
      {inbox.hasNextPage ? (
        <Button
          variant="outline"
          className="mt-3"
          onClick={() => void inbox.fetchNextPage()}
          disabled={inbox.isFetchingNextPage}
        >
          Ver más
        </Button>
      ) : null}
    </>
  );
}
