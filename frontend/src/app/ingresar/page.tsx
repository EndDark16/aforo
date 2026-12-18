import type { Metadata } from "next";
import Link from "next/link";

import { AuthCard } from "@/components/auth/auth-card";
import { LoginForm } from "@/components/auth/login-form";

export const metadata: Metadata = { title: "Ingresar" };

export default function LoginPage() {
  return (
    <AuthCard
      title="Ingresar"
      description="Entra a tu estudio con tu correo y contraseña."
      footer={
        <>
          ¿Tienes un estudio?{" "}
          <Link
            className="font-medium text-primary underline-offset-4 hover:underline"
            href="/registro"
          >
            Regístralo gratis
          </Link>
        </>
      }
    >
      <LoginForm />
    </AuthCard>
  );
}
