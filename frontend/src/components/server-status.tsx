"use client";

import { useQueryClient } from "@tanstack/react-query";
import { CloudOff, Loader2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { API_BASE, onServerTrouble } from "@/lib/api";

/** How long /api/health may take before we tell people the free-tier server is waking up. */
export const WAKING_AFTER_MS = 3_000;
const RETRY_EVERY_MS = 3_000;

type Status = "ok" | "waking" | "offline";

/**
 * Banner for the two states the app cannot fix by itself: the API is asleep (Render's free plan
 * spins it down after inactivity) or the device is offline. It probes /api/health until it answers.
 */
export function ServerStatus() {
  const [status, setStatusState] = useState<Status>("ok");
  const current = useRef<Status>("ok");
  const probing = useRef(false);
  const queryClient = useQueryClient();

  useEffect(() => {
    let cancelled = false;
    const setStatus = (next: Status) => {
      // Whatever failed while the server slept is fetched again once it answers.
      if (next === "ok" && current.current !== "ok")
        void queryClient.invalidateQueries();
      current.current = next;
      setStatusState(next);
    };
    let timers: ReturnType<typeof setTimeout>[] = [];
    const later = (fn: () => void, ms: number) =>
      timers.push(setTimeout(fn, ms));

    const probe = async () => {
      if (probing.current || cancelled) return;
      probing.current = true;
      const slow = setTimeout(
        () => !cancelled && setStatus("waking"),
        WAKING_AFTER_MS,
      );
      timers.push(slow);
      try {
        const response = await fetch(`${API_BASE}/health`, {
          cache: "no-store",
        });
        if (!response.ok) throw new Error(String(response.status));
        clearTimeout(slow);
        probing.current = false;
        if (cancelled) return;
        setStatus("ok");
      } catch {
        clearTimeout(slow);
        probing.current = false;
        if (cancelled) return;
        if (!navigator.onLine) {
          setStatus("offline");
          return;
        }
        setStatus("waking");
        later(() => void probe(), RETRY_EVERY_MS);
      }
    };

    const goOffline = () => setStatus("offline");
    const goOnline = () => void probe();
    window.addEventListener("offline", goOffline);
    window.addEventListener("online", goOnline);
    const stopTrouble = onServerTrouble(() => void probe());
    if (!navigator.onLine) goOffline();
    else void probe();

    return () => {
      cancelled = true;
      timers.forEach(clearTimeout);
      timers = [];
      window.removeEventListener("offline", goOffline);
      window.removeEventListener("online", goOnline);
      stopTrouble();
    };
  }, [queryClient]);

  if (status === "ok") return null;
  return (
    <div
      role="status"
      className="sticky top-0 z-50 flex items-center justify-center gap-2 bg-foreground px-4 py-2 text-center text-sm text-background"
    >
      {status === "waking" ? (
        <>
          <Loader2 className="size-4 animate-spin" aria-hidden />
          Despertando el servidor… puede tardar hasta un minuto.
        </>
      ) : (
        <>
          <CloudOff className="size-4" aria-hidden />
          Sin conexión. Revisa tu internet; reintentaremos al volver.
        </>
      )}
    </div>
  );
}
