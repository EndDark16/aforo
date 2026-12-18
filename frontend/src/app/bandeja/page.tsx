"use client";

import { Mail } from "lucide-react";

import {
  EmptyState,
  ErrorState,
  LoadingRows,
  PageHeader,
} from "@/components/states";
import { Button } from "@/components/ui/button";
import { usePaged } from "@/hooks/use-paged";
import { useAuth } from "@/lib/auth";
import { capitalize, formatDateTime } from "@/lib/format";
import { qk } from "@/lib/queries";
import type { Notification } from "@/lib/types";

export default function InboxPage() {
  const { timezone } = useAuth();
  const inbox = usePaged<Notification>(qk.inbox, "/v1/notifications/me");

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
        <EmptyState title="No tienes mensajes." />
      ) : (
        <ul className="space-y-2">
          {inbox.items.map((n) => (
            <li key={n.id}>
              <details className="group rounded-xl border bg-card p-4 open:shadow-sm">
                <summary className="flex cursor-pointer list-none items-start gap-3">
                  <Mail
                    className="mt-0.5 size-4 shrink-0 text-primary"
                    aria-hidden
                  />
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium">{n.subject}</span>
                    <span className="block text-xs text-muted-foreground">
                      {capitalize(formatDateTime(n.created_at, timezone))}
                    </span>
                  </span>
                </summary>
                <p className="mt-3 text-sm whitespace-pre-line text-muted-foreground">
                  {n.body_text}
                </p>
              </details>
            </li>
          ))}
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
