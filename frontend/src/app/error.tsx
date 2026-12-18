"use client";

import { Brand } from "@/components/brand";
import { Button } from "@/components/ui/button";

export default function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <main
      className="flex min-h-screen flex-col items-center justify-center gap-4 px-4 text-center"
      role="alert"
    >
      <Brand />
      <h1 className="text-2xl font-semibold">Algo salió mal</h1>
      <p className="text-muted-foreground">
        Intenta de nuevo. Si sigue pasando, escríbenos con este código.
      </p>
      {error.digest ? (
        <code className="rounded bg-muted px-2 py-1 text-xs">
          {error.digest}
        </code>
      ) : null}
      <Button onClick={reset}>Reintentar</Button>
    </main>
  );
}
