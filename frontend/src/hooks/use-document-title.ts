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
    const wanted = [title, studio, "Aforo"].filter(Boolean).join(" · ");
    const apply = () => {
      if (document.title !== wanted) document.title = wanted;
    };
    apply();
    // Next streams the route's metadata title in after the page renders; keep ours on top of it.
    const observer = new MutationObserver(apply);
    observer.observe(document.head, {
      subtree: true,
      childList: true,
      characterData: true,
    });
    return () => observer.disconnect();
  }, [title, studio]);
}

/** The same for server-rendered parts of a page, as a component. */
export function DocumentTitle({ title }: { title: string | null | undefined }) {
  useDocumentTitle(title);
  return null;
}
