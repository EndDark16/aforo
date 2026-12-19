"use client";

import { useParams } from "next/navigation";

import { AuthCard } from "@/components/auth/auth-card";
import { LoginForm } from "@/components/auth/login-form";
import { StudioGate } from "@/components/auth/studio-gate";

export default function StudioLoginPage() {
  const { slug } = useParams<{ slug: string }>();
  return (
    <StudioGate slug={slug}>
      {(studio) => (
        <AuthCard title={`Ingresar a ${studio.name}`}>
          <LoginForm slug={studio.slug} />
        </AuthCard>
      )}
    </StudioGate>
  );
}
