"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import type { z } from "zod";

import { AuthCard } from "@/components/auth/auth-card";
import { StudioGate } from "@/components/auth/studio-gate";
import { Field } from "@/components/auth/fields";
import { PrivacyCheck } from "@/components/auth/privacy-check";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { homeFor, useAuth } from "@/lib/auth";
import { registerClientSchema } from "@/lib/schemas";
import type { AuthSession, Role } from "@/lib/types";

type Values = z.input<typeof registerClientSchema>;
type Parsed = z.output<typeof registerClientSchema>;

export default function ClientRegisterPage() {
  const { slug } = useParams<{ slug: string }>();
  return (
    <StudioGate slug={slug}>
      {(studio) => <RegisterForm slug={studio.slug} name={studio.name} />}
    </StudioGate>
  );
}

function RegisterForm({ slug, name }: { slug: string; name: string }) {
  const { signIn } = useAuth();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const form = useForm<Values, unknown, Parsed>({
    resolver: zodResolver(registerClientSchema),
    defaultValues: {
      studio_slug: slug,
      full_name: "",
      email: "",
      phone: "",
      password: "",
    },
  });
  const { errors } = form.formState;

  const onSubmit = form.handleSubmit(async (values) => {
    setError(null);
    try {
      const session = await api<AuthSession>("/v1/auth/register", {
        method: "POST",
        body: values,
        auth: false,
      });
      await signIn(session);
      router.replace(homeFor(session.role as Role));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "No se pudo crear la cuenta.",
      );
    }
  });

  return (
    <AuthCard
      title="Crea tu cuenta"
      description={`Para reservar clases en ${name}.`}
      footer={
        <>
          ¿Ya tienes cuenta?{" "}
          <Link
            className="font-medium text-primary underline-offset-4 hover:underline"
            href={`/e/${slug}`}
          >
            Ingresa
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        {error ? (
          <Alert variant="destructive">
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        ) : null}
        <Field
          id="full_name"
          label="Nombre completo"
          autoComplete="name"
          error={errors.full_name}
          registration={form.register("full_name")}
        />
        <Field
          id="email"
          label="Correo"
          type="email"
          autoComplete="email"
          error={errors.email}
          registration={form.register("email")}
        />
        <Field
          id="phone"
          label="Celular (opcional)"
          type="tel"
          autoComplete="tel"
          error={errors.phone}
          registration={form.register("phone")}
        />
        <Field
          id="password"
          label="Contraseña"
          type="password"
          autoComplete="new-password"
          hint="Mínimo 10 caracteres."
          error={errors.password}
          registration={form.register("password")}
        />
        <PrivacyCheck
          control={form.control}
          name="accept_privacy"
          error={errors.accept_privacy}
        />
        <Button
          type="submit"
          className="w-full"
          disabled={form.formState.isSubmitting}
        >
          {form.formState.isSubmitting ? "Creando cuenta…" : "Crear cuenta"}
        </Button>
      </form>
    </AuthCard>
  );
}
