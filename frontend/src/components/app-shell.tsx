"use client";

import {
  BarChart3,
  CalendarDays,
  CreditCard,
  LayoutGrid,
  LogOut,
  Mail,
  Menu,
  Package,
  ScrollText,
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
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { useAuth } from "@/lib/auth";
import type { Role } from "@/lib/types";
import { cn } from "@/lib/utils";

interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  roles: Role[];
}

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
}

function NavList({
  items,
  variant = "side",
  onNavigate,
  pathname,
}: NavProps & { pathname: string | null }) {
  return (
    <>
      {items.map(({ href, label, icon: Icon }) => {
        const active = isActive(pathname, href);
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
            <Icon
              className={variant === "side" ? "size-4" : "size-5"}
              aria-hidden
            />
            {label}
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
  const items = NAV.filter(
    (item) => role !== null && item.roles.includes(role),
  );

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
              <SheetHeader>
                <SheetTitle>{session?.studio.name}</SheetTitle>
              </SheetHeader>
              <nav className="flex flex-col gap-1 px-4" aria-label="Principal">
                <NavLinks items={items} onNavigate={() => setOpen(false)} />
              </nav>
            </SheetContent>
          </Sheet>
          <Brand href={items[0]?.href ?? "/"} />
          <span className="hidden truncate text-sm text-muted-foreground sm:inline">
            {session?.studio.name}
          </span>
          <div className="ml-auto flex items-center gap-2">
            <span className="hidden text-sm md:inline">
              {session?.user.full_name}
            </span>
            {role !== "client" ? (
              <Button variant="ghost" size="icon" asChild>
                <Link
                  href="/bandeja"
                  aria-label="Bandeja de correos"
                  title="Bandeja de correos"
                >
                  <Mail className="size-4" />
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
          <NavLinks items={items} />
        </nav>
        <main className="min-w-0 flex-1 pb-20 lg:pb-0">{children}</main>
      </div>
      {role === "client" ? (
        <nav
          className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t bg-background lg:hidden"
          aria-label="Accesos rápidos"
        >
          <NavLinks items={items} variant="bottom" />
        </nav>
      ) : null}
    </div>
  );
}
