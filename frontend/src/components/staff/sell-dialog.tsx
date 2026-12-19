"use client";

import { useQuery } from "@tanstack/react-query";
import { Search, UserPlus } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useAction } from "@/hooks/use-action";
import { ApiError, api, newIdempotencyKey } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  PAYMENT_METHOD,
  formatCOP,
  formatDay,
  localDateKey,
} from "@/lib/format";
import { qk } from "@/lib/queries";
import type { Member, Package, PaymentMethod, Purchase } from "@/lib/types";
import { cn } from "@/lib/utils";

type ClientRef = Pick<Member, "user_id" | "full_name"> &
  Partial<Pick<Member, "email" | "phone">>;

interface Props {
  client?: ClientRef;
  trigger: React.ReactNode;
}

const DAY_MS = 24 * 60 * 60 * 1000;

/** The last day the credits can be used: the purchase's local date plus the package's validity. */
export function expiryDate(
  now: Date,
  validityDays: number,
  timezone: string,
): Date {
  const today = localDateKey(now, timezone);
  return new Date(
    new Date(`${today}T12:00:00Z`).getTime() + validityDays * DAY_MS,
  );
}

/**
 * Sell a package at the front desk (audit I7): find the client by name, email or phone (or sign
 * them up here), pick the package and payment, and confirm after reading the summary.
 */
export function SellDialog({ client, trigger }: Props) {
  const { timezone } = useAuth();
  const [open, setOpen] = useState(false);
  const [buyer, setBuyer] = useState<ClientRef | null>(client ?? null);
  const [step, setStep] = useState<"form" | "review">("form");
  const [packageId, setPackageId] = useState("");
  const [method, setMethod] = useState<PaymentMethod>("cash");
  const [note, setNote] = useState("");
  const [temporary, setTemporary] = useState<string | null>(null);
  // A fresh key each time the dialog opens; retries of the same sale reuse it.
  const key = useMemo(() => (open ? newIdempotencyKey() : ""), [open]);
  const packages = useQuery({
    queryKey: qk.packages,
    queryFn: () => api<Package[]>("/v1/packages"),
    enabled: open,
  });
  const forSale = (packages.data ?? []).filter((p) => p.active);
  const selected = forSale.find((p) => p.id === packageId);

  const reset = () => {
    setBuyer(client ?? null);
    setStep("form");
    setPackageId("");
    setMethod("cash");
    setNote("");
    setTemporary(null);
  };

  const sell = useAction({
    run: () =>
      api<Purchase>("/v1/purchases", {
        method: "POST",
        idempotencyKey: key,
        body: {
          client_id: buyer?.user_id,
          package_id: packageId,
          method,
          note: note.trim() || null,
        },
      }),
    success: (p) =>
      `Venta registrada: ${p.credits ?? ""} créditos para ${buyer?.full_name ?? p.client_name ?? "el cliente"}.`,
    invalidate: [qk.purchases, qk.clients, qk.reports],
    onSuccess: () => {
      setOpen(false);
      reset();
    },
  });

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) reset();
      }}
    >
      <DialogTrigger asChild>{trigger}</DialogTrigger>
      <DialogContent className="max-h-[90dvh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {step === "review" ? "Confirma la venta" : "Vender paquete"}
          </DialogTitle>
          <DialogDescription>
            {step === "review"
              ? "Revisa los datos antes de registrar el pago."
              : client
                ? `Para ${client.full_name}.`
                : "Registra un pago recibido en el estudio."}
          </DialogDescription>
        </DialogHeader>

        {step === "review" && buyer && selected ? (
          <dl className="space-y-2 rounded-lg border p-4 text-sm">
            <Row label="Cliente" value={buyer.full_name} />
            <Row label="Paquete" value={selected.name} />
            <Row label="Créditos" value={`${selected.credits} clases`} />
            <Row
              label="Vence"
              value={formatDay(
                expiryDate(new Date(), selected.validity_days, timezone),
                timezone,
              )}
            />
            <Row label="Medio de pago" value={PAYMENT_METHOD[method]} />
            <div className="flex justify-between gap-4 border-t pt-2 text-base">
              <dt className="font-medium">Total</dt>
              <dd className="font-semibold tabular-nums">
                {formatCOP(selected.price_cop)}
              </dd>
            </div>
          </dl>
        ) : (
          <form
            id="sell-form"
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              if (buyer && selected) setStep("review");
            }}
          >
            {!client ? (
              <ClientField
                value={buyer}
                onChange={(next, password) => {
                  setBuyer(next);
                  setTemporary(password ?? null);
                }}
              />
            ) : null}
            {temporary ? (
              <Alert>
                <AlertDescription>
                  Cuenta creada. Contraseña temporal para entregarle:{" "}
                  <code className="rounded bg-muted px-1.5 py-0.5 font-mono">
                    {temporary}
                  </code>
                  . No se volverá a mostrar.
                </AlertDescription>
              </Alert>
            ) : null}
            <div className="space-y-1.5">
              <Label htmlFor="sell-package">Paquete</Label>
              <Select value={packageId} onValueChange={setPackageId}>
                <SelectTrigger id="sell-package" className="w-full">
                  <SelectValue placeholder="Elige un paquete" />
                </SelectTrigger>
                <SelectContent>
                  {forSale.map((p) => (
                    <SelectItem key={p.id} value={p.id}>
                      {p.name} · {p.credits} clases · {formatCOP(p.price_cop)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="sell-method">Medio de pago</Label>
              <Select
                value={method}
                onValueChange={(v) => setMethod(v as PaymentMethod)}
              >
                <SelectTrigger id="sell-method" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {Object.entries(PAYMENT_METHOD).map(([value, label]) => (
                    <SelectItem key={value} value={value}>
                      {label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="sell-note">Nota (opcional)</Label>
              <Textarea
                id="sell-note"
                maxLength={500}
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
            </div>
          </form>
        )}

        <DialogFooter>
          {step === "review" ? (
            <>
              <Button
                variant="outline"
                onClick={() => setStep("form")}
                disabled={sell.isPending}
              >
                Volver
              </Button>
              <Button onClick={() => sell.mutate()} disabled={sell.isPending}>
                {sell.isPending ? "Registrando…" : "Confirmar venta"}
              </Button>
            </>
          ) : (
            <Button
              type="submit"
              form="sell-form"
              disabled={!buyer || !selected}
            >
              Revisar venta
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-4">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="text-right font-medium">{value}</dd>
    </div>
  );
}

/** Search the studio's clients by name, email or phone, or sign up a new one in place. */
function ClientField({
  value,
  onChange,
}: {
  value: ClientRef | null;
  onChange: (client: ClientRef | null, temporaryPassword?: string) => void;
}) {
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(text.trim()), 250);
    return () => window.clearTimeout(timer);
  }, [text]);

  const results = useQuery({
    queryKey: [...qk.clients, "search", query],
    queryFn: () =>
      api<{ items: Member[] }>("/v1/clients", {
        query: { q: query, limit: "6" },
      }),
    enabled: value === null && !creating && query.length >= 2,
  });

  if (value)
    return (
      <div className="space-y-1.5">
        <p className="text-sm font-medium">Cliente</p>
        <div className="flex items-center justify-between gap-2 rounded-lg border bg-muted/40 px-3 py-2">
          <div className="min-w-0">
            <p className="font-medium break-words">{value.full_name}</p>
            {value.email ? (
              <p className="text-xs break-all text-muted-foreground">
                {value.email}
              </p>
            ) : null}
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => onChange(null)}
          >
            Cambiar
          </Button>
        </div>
      </div>
    );

  if (creating)
    return (
      <NewClientForm
        initial={text}
        onCancel={() => setCreating(false)}
        onCreated={(client, password) => {
          setCreating(false);
          onChange(client, password);
        }}
      />
    );

  const items = results.data?.items ?? [];
  return (
    <div className="space-y-1.5">
      <Label htmlFor="sell-client">Cliente</Label>
      <div className="relative">
        <Search
          className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
          aria-hidden
        />
        <Input
          id="sell-client"
          className="pl-9"
          placeholder="Nombre, correo o celular"
          autoComplete="off"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
      </div>
      {query.length >= 2 && !results.isPending ? (
        items.length > 0 ? (
          <ul
            className="divide-y overflow-hidden rounded-lg border"
            aria-label="Clientes encontrados"
          >
            {items.map((c) => (
              <li key={c.user_id}>
                <button
                  type="button"
                  className="w-full px-3 py-2 text-left text-sm hover:bg-accent focus-visible:bg-accent focus-visible:outline-none"
                  onClick={() => onChange(c)}
                >
                  <span className="block font-medium">{c.full_name}</span>
                  <span className="block text-xs break-all text-muted-foreground">
                    {[c.email, c.phone].filter(Boolean).join(" · ")}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground" role="status">
            No hay clientes con ese dato.
          </p>
        )
      ) : null}
      <Button
        type="button"
        variant="outline"
        size="sm"
        onClick={() => setCreating(true)}
      >
        <UserPlus className="size-4" aria-hidden /> Cliente nuevo
      </Button>
    </div>
  );
}

function NewClientForm({
  initial,
  onCancel,
  onCreated,
}: {
  initial: string;
  onCancel: () => void;
  onCreated: (client: ClientRef, temporaryPassword: string) => void;
}) {
  const looksLikeEmail = initial.includes("@");
  const [name, setName] = useState(looksLikeEmail ? "" : initial);
  const [email, setEmail] = useState(looksLikeEmail ? initial : "");
  const [phone, setPhone] = useState("");
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const create = async () => {
    setError(null);
    if (name.trim().length < 2 || !email.includes("@")) {
      setError("Escribe el nombre y un correo válido.");
      return;
    }
    if (!consent) {
      setError("Confirma que el cliente autorizó el tratamiento de sus datos.");
      return;
    }
    setSaving(true);
    try {
      const created = await api<{
        client: Member;
        temporary_password: string;
      }>("/v1/clients", {
        method: "POST",
        body: {
          full_name: name.trim(),
          email: email.trim(),
          phone: phone.trim() || null,
          privacy_confirmed_by_staff: true,
        },
      });
      onCreated(created.client, created.temporary_password);
    } catch (err) {
      setError(
        err instanceof ApiError && err.code === "EMAIL_TAKEN"
          ? "Ya hay un cliente con ese correo en el estudio. Búscalo por su nombre."
          : err instanceof Error
            ? err.message
            : "No se pudo crear el cliente.",
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <fieldset className="space-y-3 rounded-lg border p-3">
      <legend className="px-1 text-sm font-medium">Cliente nuevo</legend>
      <div className="space-y-1.5">
        <Label htmlFor="new-client-name">Nombre completo</Label>
        <Input
          id="new-client-name"
          autoComplete="off"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="new-client-email">Correo</Label>
        <Input
          id="new-client-email"
          type="email"
          autoComplete="off"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="new-client-phone">Celular (opcional)</Label>
        <Input
          id="new-client-phone"
          type="tel"
          autoComplete="off"
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
        />
      </div>
      <div className="flex items-start gap-2">
        <Checkbox
          id="new-client-consent"
          checked={consent}
          onCheckedChange={(v) => setConsent(v === true)}
          className="mt-0.5"
        />
        <Label
          htmlFor="new-client-consent"
          className="leading-snug font-normal"
        >
          El cliente autorizó el tratamiento de sus datos personales según la
          política de privacidad.
        </Label>
      </div>
      {error ? (
        <p className={cn("text-sm text-destructive")} role="alert">
          {error}
        </p>
      ) : null}
      <div className="flex gap-2">
        <Button type="button" size="sm" onClick={create} disabled={saving}>
          {saving ? "Creando…" : "Crear cliente"}
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </fieldset>
  );
}
