"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import type { z } from "zod";

import { Field } from "@/components/auth/fields";
import { StudioPicker } from "@/components/auth/studio-picker";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { homeFor, useAuth } from "@/lib/auth";
import {
  type KnownStudio,
  rememberStudio,
  useLastStudio,
} from "@/lib/last-studio";
import { loginSchema } from "@/lib/schemas";
import type { AuthSession, Role } from "@/lib/types";

type Values = z.infer<typeof loginSchema>;

export function LoginForm({ slug }: { slug?: string }) {
  const { signIn } = useAuth();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  // undefined: the person has not picked yet, so offer the studio this browser used last time.
  const [picked, setPicked] = useState<KnownStudio | null | undefined>();
  const remembered = useLastStudio();
  const studio = picked === undefined ? remembered : picked;
  const form = useForm<Values>({
    resolver: zodResolver(loginSchema),
    defaultValues: { studio_slug: slug ?? "", email: "", password: "" },
  });

  const pick = (next: KnownStudio | null) => {
    setPicked(next);
    form.setValue("studio_slug", slug ?? next?.slug ?? "", {
      shouldValidate: form.formState.isSubmitted,
    });
  };

  const submit = form.handleSubmit(async (values) => {
    setError(null);
    try {
      const session = await api<AuthSession>("/v1/auth/login", {
        method: "POST",
        body: values,
        auth: false,
      });
      await signIn(session);
      rememberStudio({ slug: session.studio.slug, name: session.studio.name });
      router.replace(
        homeFor(session.role as Role, session.must_change_password),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo ingresar.");
    }
  });

  const onSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    form.setValue("studio_slug", slug ?? studio?.slug ?? "");
    return submit(event);
  };

  return (
    <form onSubmit={onSubmit} className="space-y-4" noValidate>
      {error ? (
        <Alert variant="destructive">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}
      <input type="hidden" {...form.register("studio_slug")} />
      {slug ? null : (
        <StudioPicker
          value={studio}
          onChange={pick}
          error={
            form.formState.errors.studio_slug ? "Elige tu estudio." : undefined
          }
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
      <p className="text-center text-sm text-muted-foreground">
        ¿Olvidaste tu contraseña? Pídele al estudio que la restablezca.
      </p>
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
