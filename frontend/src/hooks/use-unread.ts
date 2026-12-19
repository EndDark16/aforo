"use client";

import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { qk } from "@/lib/queries";

/** How many inbox messages are still unread, for the marks in the navigation (audit I10). */
export function useUnread(): number {
  const { status } = useAuth();
  const unread = useQuery({
    queryKey: qk.unread,
    queryFn: () => api<{ unread: number }>("/v1/notifications/me/unread"),
    enabled: status === "authenticated",
    refetchInterval: 60_000,
  });
  return unread.data?.unread ?? 0;
}
