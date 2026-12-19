"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { api, onSessionChange, refreshSession, setSession } from "./api";
import type { AuthSession, Me, Role } from "./types";

type Status = "loading" | "anonymous" | "authenticated";

interface AuthContextValue {
  status: Status;
  session: AuthSession | null;
  me: Me | null;
  role: Role | null;
  timezone: string;
  refreshMe: () => Promise<void>;
  signIn: (session: AuthSession) => Promise<void>;
  signOut: () => Promise<void>;
  /** The page someone just signed out from: guards there must not send them to the sign-in page. */
  leftFrom: string | null;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function homeFor(role: Role | null, mustChangePassword = false): string {
  if (mustChangePassword) return "/cambiar-clave";
  if (role === "client") return "/reservar";
  if (role === "owner") return "/estudio/panel";
  if (role === "coach") return "/estudio";
  return "/";
}

/**
 * Where signing out lands (audit I3): a demo visitor goes back to the home page and its demo
 * buttons; a real account goes to the sign-in page, which offers the same studio again.
 */
export function afterSignOut(isDemo: boolean): string {
  return isDemo ? "/" : "/ingresar";
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [session, setSessionState] = useState<AuthSession | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [leftFrom, setLeftFrom] = useState<string | null>(null);
  const queryClient = useQueryClient();
  const router = useRouter();

  const loadMe = useCallback(async () => {
    try {
      setMe(await api<Me>("/v1/me"));
    } catch {
      setMe(null);
    }
  }, []);

  useEffect(() => {
    const unsubscribe = onSessionChange((next) => {
      setSessionState(next);
      if (next === null) {
        setStatus("anonymous");
        setMe(null);
      }
    });
    void (async () => {
      const restored = await refreshSession();
      if (restored) {
        await loadMe();
        setStatus("authenticated");
      } else {
        setStatus("anonymous");
      }
    })();
    return () => {
      unsubscribe();
    };
  }, [loadMe]);

  const signIn = useCallback(
    async (next: AuthSession) => {
      queryClient.clear();
      setLeftFrom(null);
      setSession(next);
      await loadMe();
      setStatus("authenticated");
    },
    [loadMe, queryClient],
  );

  const signOut = useCallback(async () => {
    const destination = afterSignOut(me?.is_demo ?? false);
    try {
      await api<null>("/v1/auth/logout", { method: "POST", auth: false });
    } finally {
      setLeftFrom(window.location.pathname);
      setSession(null);
      queryClient.clear();
      router.replace(destination);
    }
  }, [me, queryClient, router]);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      session,
      me,
      role: (session?.role as Role | undefined) ?? null,
      timezone: session?.studio.timezone ?? "America/Bogota",
      refreshMe: loadMe,
      signIn,
      signOut,
      leftFrom,
    }),
    [status, session, me, loadMe, signIn, signOut, leftFrom],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside <AuthProvider>");
  return value;
}
