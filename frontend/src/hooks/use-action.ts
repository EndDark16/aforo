"use client";

import {
  useMutation,
  useQueryClient,
  type QueryKey,
} from "@tanstack/react-query";
import { toast } from "sonner";

import { ApiError } from "@/lib/api";

export interface ErrorToast {
  message: string;
  action?: { label: string; onClick: () => void };
}

interface ActionOptions<TArgs, TResult> {
  run: (args: TArgs) => Promise<TResult>;
  success?: string | ((result: TResult) => string);
  invalidate?: QueryKey[];
  onSuccess?: (result: TResult) => void;
  /** Optimistic update: apply it to the cache and return the function that undoes it. */
  optimistic?: (args: TArgs) => () => void;
  /** Replace the default error toast, for example to offer the next step. */
  errorToast?: (error: Error, args: TArgs) => ErrorToast | undefined;
}

/** A mutation that shows a toast with the Spanish error message and refreshes related queries. */
export function useAction<TArgs = void, TResult = unknown>(
  options: ActionOptions<TArgs, TResult>,
) {
  const queryClient = useQueryClient();
  const refresh = () =>
    Promise.all(
      (options.invalidate ?? []).map((queryKey) =>
        queryClient.invalidateQueries({ queryKey }),
      ),
    );
  return useMutation<TResult, Error, TArgs, { rollback?: () => void }>({
    mutationFn: options.run,
    onMutate: async (args) => {
      if (!options.optimistic) return {};
      // Do not let an in-flight refetch overwrite the optimistic state.
      await Promise.all(
        (options.invalidate ?? []).map((queryKey) =>
          queryClient.cancelQueries({ queryKey }),
        ),
      );
      return { rollback: options.optimistic(args) };
    },
    onSuccess: async (result) => {
      const message =
        typeof options.success === "function"
          ? options.success(result)
          : options.success;
      if (message) toast.success(message);
      options.onSuccess?.(result);
      await refresh();
    },
    onError: async (error, args, context) => {
      context?.rollback?.();
      const custom = options.errorToast?.(error, args);
      if (custom) toast.error(custom.message, { action: custom.action });
      else toast.error(error.message);
      if (
        context?.rollback ||
        (error instanceof ApiError && error.status === 409)
      ) {
        await refresh();
      }
    },
  });
}
