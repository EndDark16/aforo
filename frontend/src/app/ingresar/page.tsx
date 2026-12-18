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
        <div className="space-y-2">
          <p>¿Eres cliente? Entra desde el enlace que te dio tu estudio.</p>
          <p>
            ¿Tienes un estudio?{" "}
            <Link
              className="font-medium text-primary underline-offset-4 hover:underline"
              href="/registro"
            >
              Regístralo gratis
            </Link>
          </p>
          <p>
            <Link
              className="font-medium text-primary underline-offset-4 hover:underline"
              href="/"
            >
              Volver al inicio
            </Link>{" "}
            ·{" "}
            <Link
              className="font-medium text-primary underline-offset-4 hover:underline"
              href="/#demo"
            >
              Probar la demo
            </Link>
          </p>
        </div>
      }
    >
      <LoginForm />
    </AuthCard>
  );
}
