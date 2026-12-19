"use client";

import {
  BarChart3,
  CalendarDays,
  CreditCard,
  KeyRound,
  LayoutGrid,
  LogOut,
  Mail,
  Menu,
  Package,
  ScrollText,
  ShieldCheck,
  Settings,
  ShoppingBag,
  Ticket,
  Users,
  UserSquare2,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useState, type ReactNode } from "react";

import { Brand } from "@/components/brand";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { useUnread } from "@/hooks/use-unread";
import { useAuth } from "@/lib/auth";
import type { Role } from "@/lib/types";
import { cn } from "@/lib/utils";

interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  roles: Role[];
}

/**
 * On phones these four live in the bottom bar (audit I5); the menu then holds only the rest and
 * the account, so nothing appears twice.
 */
const BOTTOM: Record<Role, string[]> = {
  client: ["/reservar", "/mis-reservas", "/creditos", "/bandeja"],
  coach: ["/estudio", "/estudio/clientes", "/estudio/ventas", "/bandeja"],
  owner: ["/estudio/panel", "/estudio", "/estudio/clientes", "/estudio/ventas"],
};

const ROLE_LABEL: Record<Role, string> = {
  client: "Cliente",
  coach: "Coach",
  owner: "Dueña",
};

const INBOX: NavItem = {
  href: "/bandeja",
  label: "Bandeja",
  icon: Mail,
  roles: ["owner", "coach"],
};

const NAV: NavItem[] = [
  {
    href: "/reservar",
    label: "Reservar",
    icon: CalendarDays,
    roles: ["client"],
  },
  {
    href: "/mis-reservas",
    label: "Mis reservas",
    icon: Ticket,
    roles: ["client"],
  },
  { href: "/creditos", label: "Créditos", icon: CreditCard, roles: ["client"] },
  { href: "/bandeja", label: "Bandeja", icon: Mail, roles: ["client"] },
  { href: "/estudio/panel", label: "Panel", icon: BarChart3, roles: ["owner"] },
  {
    href: "/estudio",
    label: "Clases",
    icon: CalendarDays,
    roles: ["owner", "coach"],
  },
  {
    href: "/estudio/clientes",
    label: "Clientes",
    icon: Users,
    roles: ["owner", "coach"],
  },
  {
    href: "/estudio/ventas",
    label: "Ventas",
    icon: ShoppingBag,
    roles: ["owner", "coach"],
  },
  {
    href: "/estudio/catalogo",
    label: "Horario",
    icon: LayoutGrid,
    roles: ["owner"],
  },
  {
    href: "/estudio/paquetes",
    label: "Paquetes",
    icon: Package,
    roles: ["owner"],
  },
  {
    href: "/estudio/equipo",
    label: "Equipo",
    icon: UserSquare2,
    roles: ["owner"],
  },
  {
    href: "/estudio/ajustes",
    label: "Ajustes",
    icon: Settings,
    roles: ["owner"],
  },
  {
    href: "/estudio/auditoria",
    label: "Auditoría",
    icon: ScrollText,
    roles: ["owner"],
  },
];

function isActive(pathname: string | null, href: string): boolean {
  if (pathname === null) return false;
  if (href === "/estudio")
    return pathname === "/estudio" || pathname.startsWith("/estudio/clases");
  return pathname === href || pathname.startsWith(`${href}/`);
}

interface NavProps {
  items: NavItem[];
  variant?: "side" | "bottom";
  onNavigate?: () => void;
  /** Unread inbox messages, shown on the Bandeja link. */
  unread?: number;
}

function NavList({
  items,
  variant = "side",
  onNavigate,
  unread = 0,
  pathname,
}: NavProps & { pathname: string | null }) {
  return (
    <>
      {items.map(({ href, label, icon: Icon }) => {
        const active = isActive(pathname, href);
        const count = href === "/bandeja" ? unread : 0;
        return (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={
              variant === "side"
                ? cn(
                    "flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-foreground",
                    active && "bg-accent text-foreground",
                  )
                : cn(
                    "flex flex-col items-center gap-0.5 py-2 text-[11px] text-muted-foreground",
                    active && "text-primary",
                  )
            }
          >
            <span className="relative">
              <Icon
                className={variant === "side" ? "size-4" : "size-5"}
                aria-hidden
              />
              {count > 0 && variant === "bottom" ? (
                <span
                  className="absolute -top-1 -right-1.5 size-2 rounded-full bg-primary"
                  aria-hidden
                />
              ) : null}
            </span>
            {label}
            {count > 0 ? (
              variant === "side" ? (
                <span className="ml-auto rounded-full bg-primary px-1.5 text-[11px] leading-5 font-semibold text-primary-foreground tabular-nums">
                  {count}
                  <span className="sr-only"> sin leer</span>
                </span>
              ) : (
                <span className="sr-only">, {count} sin leer</span>
              )
            ) : null}
          </Link>
        );
      })}
    </>
  );
}

function CurrentNav(props: NavProps) {
  return <NavList {...props} pathname={usePathname()} />;
}

/** The pathname is runtime data on dynamic routes, so the highlight streams in behind Suspense. */
function NavLinks(props: NavProps) {
  return (
    <Suspense fallback={<NavList {...props} pathname={null} />}>
      <CurrentNav {...props} />
    </Suspense>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { session, me, role, signOut } = useAuth();
  const [open, setOpen] = useState(false);
  const unread = useUnread();
  const items = NAV.filter(
    (item) => role !== null && item.roles.includes(role),
  );
  const bottomHrefs = role ? BOTTOM[role] : [];
  const bottom = bottomHrefs
    .map((href) => [...items, INBOX].find((item) => item.href === href))
    .filter((item): item is NavItem => item !== undefined);
  const rest = [...items, ...(role === "client" ? [] : [INBOX])].filter(
    (item) => !bottomHrefs.includes(item.href),
  );
  const close = () => setOpen(false);

  return (
    <div className="flex min-h-screen flex-col">
      {me?.is_demo ? (
        <div className="bg-primary px-4 py-1.5 text-center text-xs font-medium text-primary-foreground">
          Estás en la demo de {session?.studio.name}. Los datos son ficticios y
          se reinician cada noche.
        </div>
      ) : null}
      <header className="sticky top-0 z-30 border-b bg-background/90 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-4 px-4">
          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger asChild>
              <Button
                variant="ghost"
                size="icon"
                className="lg:hidden"
                aria-label="Abrir menú"
              >
                <Menu />
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="w-72">
              <SheetHeader className="border-b">
                <SheetTitle>{session?.user.full_name}</SheetTitle>
                <SheetDescription>
                  {role ? ROLE_LABEL[role] : ""} · {session?.studio.name}
                </SheetDescription>
              </SheetHeader>
              {rest.length > 0 ? (
                <nav className="flex flex-col gap-1 px-4" aria-label="Más">
                  <NavLinks items={rest} onNavigate={close} unread={unread} />
                </nav>
              ) : null}
              <div
                className={cn(
                  "flex flex-col gap-1 px-4",
                  rest.length > 0 && "border-t pt-3",
                )}
              >
                <Link
                  href="/cambiar-clave"
                  onClick={close}
                  className={SIDE_LINK}
                >
                  <KeyRound className="size-4" aria-hidden />
                  Cambiar contraseña
                </Link>
                <Link href="/privacidad" onClick={close} className={SIDE_LINK}>
                  <ShieldCheck className="size-4" aria-hidden />
                  Política de privacidad
                </Link>
                <button
                  type="button"
                  className={cn(SIDE_LINK, "text-left")}
                  onClick={() => {
                    close();
                    void signOut();
                  }}
                >
                  <LogOut className="size-4" aria-hidden />
                  Salir
                </button>
              </div>
            </SheetContent>
          </Sheet>
          <Brand href={items[0]?.href ?? "/"} />
          <span className="hidden truncate text-sm text-muted-foreground sm:inline">
            {session?.studio.name}
          </span>
          <div className="ml-auto hidden items-center gap-2 lg:flex">
            <span className="text-sm">{session?.user.full_name}</span>
            {role !== "client" ? (
              <Button variant="ghost" size="icon" asChild>
                <Link
                  href="/bandeja"
                  aria-label={
                    unread > 0
                      ? `Bandeja de correos, ${unread} sin leer`
                      : "Bandeja de correos"
                  }
                  title="Bandeja de correos"
                  className="relative"
                >
                  <Mail className="size-4" />
                  {unread > 0 ? (
                    <span
                      className="absolute top-1.5 right-1.5 size-2 rounded-full bg-primary"
                      aria-hidden
                    />
                  ) : null}
                </Link>
              </Button>
            ) : null}
            <Button variant="ghost" size="sm" onClick={() => void signOut()}>
              <LogOut className="size-4" aria-hidden />
              Salir
            </Button>
          </div>
        </div>
      </header>
      <div className="mx-auto flex w-full max-w-6xl flex-1 gap-6 px-4 py-6">
        <nav
          className="hidden w-52 shrink-0 flex-col gap-1 lg:flex"
          aria-label="Principal"
        >
          <NavLinks items={items} unread={unread} />
        </nav>
        <main className="min-w-0 flex-1 pb-24 lg:pb-0">{children}</main>
      </div>
      {bottom.length > 0 ? (
        <nav
          className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t bg-background pb-[env(safe-area-inset-bottom)] lg:hidden"
          aria-label="Accesos rápidos"
        >
          <NavLinks items={bottom} variant="bottom" unread={unread} />
        </nav>
      ) : null}
    </div>
  );
}

const SIDE_LINK =
  "flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-foreground";
