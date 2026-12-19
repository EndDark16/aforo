"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import type { ReactNode } from "react";

import { AuthCard } from "@/components/auth/auth-card";
import { RouteLoading } from "@/components/route-loading";
import { buttonVariants } from "@/components/ui/button";
import { ApiError, api } from "@/lib/api";
import type { KnownStudio } from "@/lib/last-studio";

/**
 * A studio's public pages show its name, not its slug, and an unknown slug says so plainly
 * instead of showing a sign-in form that can only fail (audit I2).
 */
export function StudioGate({
  slug,
  children,
}: {
  slug: string;
  children: (studio: KnownStudio) => ReactNode;
}) {
  const studio = useQuery({
    queryKey: ["public-studio", slug],
    queryFn: () =>
      api<KnownStudio>(`/v1/public/studios/${encodeURIComponent(slug)}`, {
        auth: false,
      }),
    retry: (count, error) =>
      !(error instanceof ApiError && error.status === 404) && count < 2,
    staleTime: 5 * 60_000,
  });

  if (studio.isPending) return <RouteLoading />;
  if (studio.isError) {
    const missing =
      studio.error instanceof ApiError && studio.error.status === 404;
    return (
      <AuthCard
        title={
          missing
            ? "No encontramos este estudio"
            : "No pudimos abrir el estudio"
        }
        description={
          missing
            ? "Revisa el enlace que te dio tu estudio: puede tener un error o el estudio ya no usa Aforo."
            : "Intenta de nuevo en unos segundos."
        }
      >
        <div className="flex flex-col gap-2 sm:flex-row">
          <Link href="/" className={buttonVariants({ className: "flex-1" })}>
            Ir al inicio
          </Link>
          <Link
            href="/ingresar"
            className={buttonVariants({
              variant: "outline",
              className: "flex-1",
            })}
          >
            Buscar mi estudio
          </Link>
        </div>
      </AuthCard>
    );
  }
  return <>{children(studio.data)}</>;
}
