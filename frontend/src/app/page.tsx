import { CalendarCheck2, ListOrdered, ShieldCheck, Wallet } from "lucide-react";
import Link from "next/link";

import { Brand } from "@/components/brand";
import { DemoButtons } from "@/components/demo-buttons";
import { Button } from "@/components/ui/button";

const FEATURES = [
  {
    icon: CalendarCheck2,
    title: "Reservas sin sobrecupo",
    text: "Cada cupo se asigna una sola vez, incluso cuando cincuenta personas reservan al mismo tiempo.",
  },
  {
    icon: ListOrdered,
    title: "Lista de espera automática",
    text: "Cuando alguien cancela, el cupo se ofrece al primero de la fila con un tiempo límite para aceptarlo.",
  },
  {
    icon: Wallet,
    title: "Paquetes y créditos claros",
    text: "Cada crédito queda registrado: compra, reserva, devolución y vencimiento, siempre cuadrados.",
  },
  {
    icon: ShieldCheck,
    title: "Datos aislados por estudio",
    text: "Cada estudio ve solo su información, protegida en la base de datos y no solo en la aplicación.",
  },
];

export default function Home() {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4">
          <Brand />
          <nav className="flex items-center gap-2">
            <Button variant="ghost" asChild>
              <Link href="/ingresar">Ingresar</Link>
            </Button>
            <Button asChild>
              <Link href="/registro">Registrar estudio</Link>
            </Button>
          </nav>
        </div>
      </header>
      <main className="flex-1">
        <section className="mx-auto max-w-6xl px-4 py-16 sm:py-24">
          <p className="mb-3 text-sm font-medium text-primary">
            Para estudios boutique de fitness
          </p>
          <h1 className="max-w-3xl text-4xl font-semibold tracking-tight text-balance sm:text-5xl">
            Tus clases llenas, tus créditos en orden y tu lista de espera
            trabajando sola.
          </h1>
          <p className="mt-5 max-w-2xl text-lg text-muted-foreground">
            Aforo maneja reservas, paquetes de clases, cupos limitados,
            asistencia e inasistencias para spinning, yoga, funcional y más.
          </p>
          <div className="mt-10 max-w-3xl">
            <h2 className="mb-3 text-sm font-semibold tracking-wide text-muted-foreground uppercase">
              Prueba la demo: Pulso Studio
            </h2>
            <DemoButtons />
            <p className="mt-3 text-xs text-muted-foreground">
              Datos ficticios. La demo se reinicia todos los días.
            </p>
          </div>
        </section>
        <section className="border-t bg-secondary/40">
          <div className="mx-auto grid max-w-6xl gap-6 px-4 py-14 sm:grid-cols-2 lg:grid-cols-4">
            {FEATURES.map(({ icon: Icon, title, text }) => (
              <div key={title} className="space-y-2">
                <Icon className="size-6 text-primary" aria-hidden />
                <h3 className="font-semibold">{title}</h3>
                <p className="text-sm text-muted-foreground">{text}</p>
              </div>
            ))}
          </div>
        </section>
      </main>
      <footer className="border-t">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 px-4 py-6 text-sm text-muted-foreground">
          <span>© 2026 Aforo</span>
          <Link href="/privacidad" className="hover:underline">
            Política de privacidad
          </Link>
        </div>
      </footer>
    </div>
  );
}
