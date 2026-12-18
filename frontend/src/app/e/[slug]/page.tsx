"use client";

import { useParams } from "next/navigation";

import { AuthCard } from "@/components/auth/auth-card";
import { LoginForm } from "@/components/auth/login-form";

export default function StudioLoginPage() {
  const { slug } = useParams<{ slug: string }>();
  return (
    <AuthCard title="Ingresar" description={`Estudio: ${slug}`}>
      <LoginForm slug={slug} />
    </AuthCard>
  );
}
