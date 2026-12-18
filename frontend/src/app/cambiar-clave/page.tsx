"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import type { z } from "zod";

import { AuthCard } from "@/components/auth/auth-card";
import { Field } from "@/components/auth/fields";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { homeFor, useAuth } from "@/lib/auth";
import { changePasswordSchema } from "@/lib/schemas";
import type { AuthSession, Role } from "@/lib/types";

type Values = z.infer<typeof changePasswordSchema>;

export default function ChangePasswordPage() {
  const { status, session, signIn } = useAuth();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const form = useForm<Values>({
    resolver: zodResolver(changePasswordSchema),
    defaultValues: { current_password: "", new_password: "", confirm: "" },
  });
  const { errors } = form.formState;

  useEffect(() => {
    if (status === "anonymous") router.replace("/ingresar");
  }, [status, router]);

  const onSubmit = form.handleSubmit(
    async ({ current_password, new_password }) => {
      setError(null);
      try {
        const next = await api<AuthSession>("/v1/auth/change-password", {
          method: "POST",
          body: { current_password, new_password },
        });
        await signIn(next);
        router.replace(homeFor(next.role as Role));
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "No se pudo cambiar la contraseña.",
        );
      }
    },
  );

  return (
    <AuthCard
      title="Cambia tu contraseña"
      description={
        session?.must_change_password
          ? "Ingresaste con una contraseña temporal. Elige una nueva para continuar."
          : "Elige una contraseña nueva de al menos 10 caracteres."
      }
    >
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        {error ? (
          <Alert variant="destructive">
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        ) : null}
        <Field
          id="current_password"
          label="Contraseña actual"
          type="password"
          autoComplete="current-password"
          error={errors.current_password}
          registration={form.register("current_password")}
        />
        <Field
          id="new_password"
          label="Nueva contraseña"
          type="password"
          autoComplete="new-password"
          error={errors.new_password}
          registration={form.register("new_password")}
        />
        <Field
          id="confirm"
          label="Repite la nueva contraseña"
          type="password"
          autoComplete="new-password"
          error={errors.confirm}
          registration={form.register("confirm")}
        />
        <Button
          type="submit"
          className="w-full"
          disabled={form.formState.isSubmitting}
        >
          Guardar contraseña
        </Button>
      </form>
    </AuthCard>
  );
}
