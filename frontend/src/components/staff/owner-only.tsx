"use client";

import type { ReactNode } from "react";

import { RequireRole } from "@/components/require-role";

export function OwnerOnly({ children }: { children: ReactNode }) {
  return (
    <RequireRole roles={["owner"]} waitForRole>
      {children}
    </RequireRole>
  );
}
