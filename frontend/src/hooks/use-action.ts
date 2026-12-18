"use client";

import {
  useMutation,
  useQueryClient,
  type QueryKey,
} from "@tanstack/react-query";
import { toast } from "sonner";

import { ApiError } from "@/lib/api";

interface ActionOptions<TArgs, TResult> {
  run: (args: TArgs) => Promise<TResult>;
  success?: string | ((result: TResult) => string);
  invalidate?: QueryKey[];
  onSuccess?: (result: TResult) => void;
}

/** A mutation that shows a toast with the Spanish error message and refreshes related queries. */
export function useAction<TArgs = void, TResult = unknown>(
  options: ActionOptions<TArgs, TResult>,
) {
  const queryClient = useQueryClient();
  return useMutation<TResult, Error, TArgs>({
    mutationFn: options.run,
    onSuccess: async (result) => {
      const message =
        typeof options.success === "function"
          ? options.success(result)
          : options.success;
      if (message) toast.success(message);
      options.onSuccess?.(result);
      await Promise.all(
        (options.invalidate ?? []).map((queryKey) =>
          queryClient.invalidateQueries({ queryKey }),
        ),
      );
    },
    onError: async (error) => {
      toast.error(error.message);
      if (error instanceof ApiError && error.status === 409) {
        await Promise.all(
          (options.invalidate ?? []).map((queryKey) =>
            queryClient.invalidateQueries({ queryKey }),
          ),
        );
      }
    },
  });
}
