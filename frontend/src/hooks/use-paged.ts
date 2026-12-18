"use client";

import { useInfiniteQuery, type QueryKey } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { Page } from "@/lib/types";

/** Cursor pagination over the API's `{items, next_cursor}` pages. */
export function usePaged<T>(
  key: QueryKey,
  path: string,
  query: Record<string, string | undefined> = {},
  limit = 30,
) {
  const result = useInfiniteQuery({
    queryKey: [...key, query],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      api<Page<T>>(path, { query: { ...query, limit, cursor: pageParam } }),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
  const items = result.data?.pages.flatMap((p) => p.items) ?? [];
  return { ...result, items };
}
