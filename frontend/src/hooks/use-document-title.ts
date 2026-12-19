"use client";

import { useEffect } from "react";

import { useAuth } from "@/lib/auth";

/**
 * Every page names itself in the browser tab and history: "Reservar · Pulso Studio · Aforo" once
 * signed in, "Ingresar a Pulso Studio · Aforo" before (audit P1).
 */
export function useDocumentTitle(title: string | null | undefined): void {
  const { me } = useAuth();
  const studio = me?.studio.name;
  useEffect(() => {
    if (!title) return;
    document.title = [title, studio, "Aforo"].filter(Boolean).join(" · ");
  }, [title, studio]);
}

/** The same for server-rendered parts of a page, as a component. */
export function DocumentTitle({ title }: { title: string | null | undefined }) {
  useDocumentTitle(title);
  return null;
}
