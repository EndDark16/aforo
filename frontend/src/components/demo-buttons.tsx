"use client";

import { Dumbbell, LineChart, UserRound } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { homeFor, useAuth } from "@/lib/auth";
import type { AuthSession, Role } from "@/lib/types";

const OPTIONS: {
  role: Role;
  label: string;
  hint: string;
  icon: typeof UserRound;
}[] = [
  {
    role: "client",
    label: "Entrar como cliente",
    hint: "Reserva, cancela y usa la lista de espera",
    icon: UserRound,
  },
  {
    role: "coach",
    label: "Entrar como coach",
    hint: "Toma asistencia y vende paquetes",
    icon: Dumbbell,
  },
  {
    role: "owner",
    label: "Entrar como dueña",
    hint: "Panel, reportes y configuración",
    icon: LineChart,
  },
];

export function DemoButtons() {
  const { signIn } = useAuth();
  const router = useRouter();
  const [pending, setPending] = useState<Role | null>(null);

  const enter = async (role: Role) => {
    setPending(role);
    try {
      const session = await api<AuthSession>("/v1/demo/login", {
        method: "POST",
        body: { role },
        auth: false,
      });
      await signIn(session);
      router.push(homeFor(role));
    } catch (error) {
      toast.error(
        error instanceof Error ? error.message : "La demo no está disponible.",
      );
      setPending(null);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
      {OPTIONS.map(({ role, label, hint, icon: Icon }) => (
        <Button
          key={role}
          variant={role === "client" ? "default" : "outline"}
          className="h-auto flex-col items-start gap-1 p-4 text-left whitespace-normal"
          disabled={pending !== null}
          onClick={() => void enter(role)}
        >
          <span className="flex items-center gap-2 font-semibold">
            <Icon className="size-4" aria-hidden />
            {pending === role ? "Entrando…" : label}
          </span>
          <span className="text-xs font-normal opacity-80">{hint}</span>
        </Button>
      ))}
    </div>
  );
}
