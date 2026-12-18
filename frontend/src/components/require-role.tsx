"use client";

import { useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { LoadingRows } from "@/components/states";
import { homeFor, useAuth } from "@/lib/auth";
import type { Role } from "@/lib/types";

/**
 * Client-side guard. The API enforces every permission; this only routes people to the right screens.
 * While the session is being restored the page renders normally (its own queries wait for the token
 * in `api()`), so the segment is part of the prerendered shell; once the role is known, anyone who
 * does not belong here is redirected.
 */
export function RequireRole({
  roles,
  children,
  waitForRole = false,
}: {
  roles: Role[];
  children: ReactNode;
  /** Hold the content until the role is confirmed, for pages whose queries other roles may not run. */
  waitForRole?: boolean;
}) {
  const { status, role, session } = useAuth();
  const router = useRouter();
  const allowed =
    status === "authenticated" && role !== null && roles.includes(role);
  const mustChange = session?.must_change_password ?? false;

  useEffect(() => {
    if (status === "anonymous") router.replace("/ingresar");
    else if (status === "authenticated" && mustChange)
      router.replace("/cambiar-clave");
    else if (status === "authenticated" && !allowed)
      router.replace(homeFor(role));
  }, [status, allowed, mustChange, role, router]);

  if ((status === "loading" && !waitForRole) || (allowed && !mustChange))
    return <>{children}</>;
  return (
    <div className="mx-auto w-full max-w-5xl p-6">
      <LoadingRows rows={3} />
    </div>
  );
}
