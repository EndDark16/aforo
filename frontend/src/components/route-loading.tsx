import { LoadingRows } from "@/components/states";

/** Suspense fallback for routes whose content depends on runtime URL data. */
export function RouteLoading() {
  return (
    <div className="mx-auto w-full max-w-5xl px-4 py-8">
      <LoadingRows />
    </div>
  );
}
