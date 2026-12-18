"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import type { z } from "zod";

import { Field } from "@/components/auth/fields";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { homeFor, useAuth } from "@/lib/auth";
import { loginSchema } from "@/lib/schemas";
import type { AuthSession, Role } from "@/lib/types";

type Values = z.infer<typeof loginSchema>;

export function LoginForm({ slug }: { slug?: string }) {
  const { signIn } = useAuth();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const form = useForm<Values>({
    resolver: zodResolver(loginSchema),
    defaultValues: { studio_slug: slug ?? "", email: "", password: "" },
  });

  const onSubmit = form.handleSubmit(async (values) => {
    setError(null);
    try {
      const session = await api<AuthSession>("/v1/auth/login", {
        method: "POST",
        body: values,
        auth: false,
      });
      await signIn(session);
      router.replace(
        homeFor(session.role as Role, session.must_change_password),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo ingresar.");
    }
  });

  return (
    <form onSubmit={onSubmit} className="space-y-4" noValidate>
      {error ? (
        <Alert variant="destructive">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}
      {slug ? (
        <input type="hidden" {...form.register("studio_slug")} />
      ) : (
        <Field
          id="studio_slug"
          label="Estudio"
          placeholder="pulso-demo"
          hint="El identificador que aparece en el enlace de tu estudio."
          error={form.formState.errors.studio_slug}
          registration={form.register("studio_slug")}
        />
      )}
      <Field
        id="email"
        label="Correo"
        type="email"
        autoComplete="email"
        error={form.formState.errors.email}
        registration={form.register("email")}
      />
      <Field
        id="password"
        label="Contraseña"
        type="password"
        autoComplete="current-password"
        error={form.formState.errors.password}
        registration={form.register("password")}
      />
      <Button
        type="submit"
        className="w-full"
        disabled={form.formState.isSubmitting}
      >
        {form.formState.isSubmitting ? "Ingresando…" : "Ingresar"}
      </Button>
      {slug ? (
        <p className="text-center text-sm text-muted-foreground">
          ¿Primera vez?{" "}
          <Link
            className="font-medium text-primary underline-offset-4 hover:underline"
            href={`/e/${slug}/registro`}
          >
            Crea tu cuenta
          </Link>
        </p>
      ) : null}
    </form>
  );
}
