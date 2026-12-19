import {
  BookOpen,
  CalendarCheck2,
  Code2,
  ListOrdered,
  RefreshCcw,
  ShieldCheck,
  Wallet,
} from "lucide-react";
import Image from "next/image";
import Link from "next/link";

import { Brand } from "@/components/brand";
import { DemoButtons } from "@/components/demo-buttons";
import { Button } from "@/components/ui/button";

const REPO_URL = "https://github.com/EndDark16/aforo";
// Rendered at build time, so the server-side API_URL (the same one the /api rewrite uses) is available.
const API_DOCS_URL = `${process.env.API_URL ?? "http://localhost:8000"}/docs`;

// What each person does with Aforo, before any word about how it is built (audit P5).
const FEATURES = [
  {
    who: "Clientes",
    text: "Reservan desde el celular, cancelan a tiempo sin perder el crédito y entran a la lista de espera cuando la clase está llena.",
  },
  {
    who: "Coaches",
    text: "Ven sus clases de hoy y mañana, toman asistencia con un toque y venden paquetes en recepción.",
  },
  {
    who: "Dueños",
    text: "Siguen ingresos y ocupación del mes, ajustan horario, paquetes y reglas, y revisan cada acción en la auditoría.",
  },
];

const CHALLENGES = [
  {
    icon: CalendarCheck2,
    title: "Cero sobrecupo",
    text: "Cada cupo se asigna una sola vez, incluso cuando cincuenta personas reservan al mismo tiempo.",
    anchor: "1-no-overbooking-under-concurrency",
  },
  {
    icon: Wallet,
    title: "Créditos que siempre cuadran",
    text: "Lotes con vencimiento y un libro de movimientos inmutable: compra, reserva, devolución y vencimiento.",
    anchor: "2-credits-that-always-add-up",
  },
  {
    icon: RefreshCcw,
    title: "Reintentos seguros",
    text: "Un doble toque o una red inestable nunca cobran dos veces: cada acción lleva su clave de idempotencia.",
    anchor: "3-safe-retries-idempotency",
  },
  {
    icon: ListOrdered,
    title: "Lista de espera confiable",
    text: "Cuando alguien cancela, el cupo se ofrece al siguiente con tiempo límite, mediante un outbox en PostgreSQL.",
    anchor: "4-reliable-waitlist-with-a-postgresql-outbox",
  },
  {
    icon: ShieldCheck,
    title: "Datos aislados por estudio",
    text: "Row Level Security en la base de datos: un estudio nunca ve la información de otro.",
    anchor: "5-tenant-isolation-with-row-level-security",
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
          <div id="demo" className="mt-10 max-w-3xl scroll-mt-20">
            <h2 className="mb-3 text-sm font-semibold tracking-wide text-muted-foreground uppercase">
              Prueba la demo: Pulso Studio
            </h2>
            <DemoButtons />
            <p className="mt-3 text-xs text-muted-foreground">
              Datos ficticios. La demo se reinicia todos los días.
            </p>
          </div>
        </section>
        <section aria-labelledby="product-title" className="border-t">
          <div className="mx-auto max-w-6xl px-4 py-14">
            <h2 id="product-title" className="mb-2 text-xl font-semibold">
              Así se ve Aforo
            </h2>
            <p className="mb-8 max-w-2xl text-muted-foreground">
              Las mismas pantallas de la demo: el calendario de un cliente en el
              celular y el panel de la dueña en el computador.
            </p>
            <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-[auto_1fr]">
              <Image
                src="/screens/375/cliente-reservar.jpg"
                alt="Calendario de reservas de un cliente en el celular, con los cupos libres de cada clase"
                width={375}
                height={812}
                className="mx-auto w-56 rounded-2xl border shadow-md sm:w-64"
              />
              <Image
                src="/screens/1366/duena-estudio-panel.jpg"
                alt="Panel de la dueña con ingresos, ocupación del mes y créditos por vencer"
                width={1366}
                height={800}
                className="hidden w-full rounded-xl border shadow-md sm:block"
              />
            </div>
            <ul className="mt-10 grid grid-cols-1 gap-6 sm:grid-cols-3">
              {FEATURES.map(({ who, text }) => (
                <li key={who} className="space-y-1">
                  <h3 className="font-semibold">{who}</h3>
                  <p className="text-sm text-muted-foreground">{text}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>
        <section
          className="border-t bg-secondary/40"
          aria-labelledby="challenges-title"
        >
          <div className="mx-auto max-w-6xl px-4 py-14">
            <h2 id="challenges-title" className="mb-2 text-xl font-semibold">
              Cómo está construido
            </h2>
            <p className="mb-8 max-w-2xl text-sm text-muted-foreground">
              Para quien quiera mirar por dentro: los cinco retos técnicos del
              proyecto y cómo se resolvió cada uno.
            </p>
            <ul className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-5">
              {CHALLENGES.map(({ icon: Icon, title, text, anchor }) => (
                <li key={title} className="space-y-2">
                  <Icon className="size-6 text-primary" aria-hidden />
                  <h3 className="font-semibold">{title}</h3>
                  <p className="text-sm text-muted-foreground">{text}</p>
                  <a
                    href={`${REPO_URL}#${anchor}`}
                    className="text-sm font-medium text-primary underline-offset-4 hover:underline"
                  >
                    Cómo se resolvió
                  </a>
                </li>
              ))}
            </ul>
            <div className="mt-8 flex flex-wrap gap-3">
              <Button variant="outline" asChild>
                <a href={API_DOCS_URL}>
                  <BookOpen className="size-4" aria-hidden /> Documentación de
                  la API
                </a>
              </Button>
              <Button variant="outline" asChild>
                <a href={REPO_URL}>
                  <Code2 className="size-4" aria-hidden /> Código fuente
                </a>
              </Button>
            </div>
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
