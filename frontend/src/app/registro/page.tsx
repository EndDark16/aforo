"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import type { z } from "zod";

import { AuthCard } from "@/components/auth/auth-card";
import { Field } from "@/components/auth/fields";
import { PrivacyCheck } from "@/components/auth/privacy-check";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { registerStudioSchema, slugify } from "@/lib/schemas";
import type { AuthSession } from "@/lib/types";

type Values = z.input<typeof registerStudioSchema>;
type Parsed = z.output<typeof registerStudioSchema>;

export default function RegisterStudioPage() {
  const { signIn } = useAuth();
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [slugTouched, setSlugTouched] = useState(false);
  const form = useForm<Values, unknown, Parsed>({
    resolver: zodResolver(registerStudioSchema),
    defaultValues: {
      studio_name: "",
      studio_slug: "",
      full_name: "",
      email: "",
      phone: "",
      password: "",
    },
  });
  const { errors } = form.formState;
  const nameField = form.register("studio_name", {
    onChange: (event: { target: { value: string } }) => {
      if (!slugTouched)
        form.setValue("studio_slug", slugify(event.target.value));
    },
  });
  const slugField = form.register("studio_slug", {
    onChange: () => setSlugTouched(true),
  });

  const onSubmit = form.handleSubmit(async (values) => {
    setError(null);
    try {
      const session = await api<AuthSession>("/v1/auth/register-studio", {
        method: "POST",
        auth: false,
        body: {
          studio_name: values.studio_name,
          studio_slug: values.studio_slug,
          timezone: "America/Bogota",
          owner: {
            full_name: values.full_name,
            email: values.email,
            password: values.password,
            phone: values.phone,
          },
        },
      });
      await signIn(session);
      router.replace("/estudio/ajustes");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "No se pudo registrar el estudio.",
      );
    }
  });

  return (
    <AuthCard
      title="Registra tu estudio"
      description="Crea tu estudio y tu cuenta de dueño. Luego configuras clases, horarios y paquetes."
      footer={
        <>
          ¿Ya tienes cuenta?{" "}
          <Link
            className="font-medium text-primary underline-offset-4 hover:underline"
            href="/ingresar"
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
          id="studio_name"
          label="Nombre del estudio"
          error={errors.studio_name}
          registration={nameField}
        />
        <Field
          id="studio_slug"
          label="Identificador del enlace"
          hint="Tus clientes entrarán por /e/identificador."
          error={errors.studio_slug}
          registration={slugField}
        />
        <Field
          id="full_name"
          label="Tu nombre"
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
          {form.formState.isSubmitting ? "Creando estudio…" : "Crear estudio"}
        </Button>
      </form>
    </AuthCard>
  );
}
