import Link from "next/link";

export function Brand({ href = "/" }: { href?: string }) {
  return (
    <Link
      href={href}
      className="flex items-center gap-2 font-semibold tracking-tight"
    >
      <span
        className="grid size-8 place-items-center rounded-lg bg-primary text-primary-foreground"
        aria-hidden
      >
        A
      </span>
      <span className="text-lg">Aforo</span>
    </Link>
  );
}
