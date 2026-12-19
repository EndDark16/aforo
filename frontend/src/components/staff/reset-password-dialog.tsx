"use client";

import { useMutation } from "@tanstack/react-query";
import { Copy, KeyRound } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { ApiError, api } from "@/lib/api";

/**
 * The owner gives a client who forgot their password a temporary one (audit I1). The person
 * must change it when they sign in; the old password and open sessions stop working.
 */
export function ResetPasswordDialog({
  userId,
  name,
}: {
  userId: string;
  name: string;
}) {
  const [open, setOpen] = useState(false);
  const reset = useMutation({
    mutationFn: () =>
      api<{ temporary_password: string }>(
        `/v1/members/${userId}/reset-password`,
        { method: "POST" },
      ),
  });

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) reset.reset();
      }}
    >
      <DialogTrigger asChild>
        <Button variant="outline">
          <KeyRound className="size-4" aria-hidden /> Restablecer contraseña
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Restablecer la contraseña de {name}</DialogTitle>
          <DialogDescription>
            Su contraseña actual dejará de funcionar y se cerrarán sus sesiones
            abiertas. Recibirá una temporal que deberá cambiar al ingresar.
          </DialogDescription>
        </DialogHeader>
        {reset.data ? (
          <Alert>
            <AlertTitle>Contraseña temporal</AlertTitle>
            <AlertDescription className="space-y-2">
              <p>Compártela por un canal privado. No se volverá a mostrar.</p>
              <div className="flex items-center gap-2">
                <code className="rounded bg-muted px-2 py-1 font-mono text-sm">
                  {reset.data.temporary_password}
                </code>
                <Button
                  size="icon"
                  variant="outline"
                  aria-label="Copiar contraseña"
                  onClick={() =>
                    void navigator.clipboard
                      .writeText(reset.data.temporary_password)
                      .then(() => toast.success("Contraseña copiada."))
                  }
                >
                  <Copy className="size-4" />
                </Button>
              </div>
            </AlertDescription>
          </Alert>
        ) : reset.isError ? (
          <Alert variant="destructive">
            <AlertDescription>
              {reset.error instanceof ApiError &&
              reset.error.code === "CONFLICT"
                ? "Esta persona usa la misma cuenta en otro estudio, así que no se puede restablecer desde aquí."
                : reset.error.message}
            </AlertDescription>
          </Alert>
        ) : null}
        <DialogFooter>
          {reset.data ? (
            <Button onClick={() => setOpen(false)}>Listo</Button>
          ) : (
            <>
              <Button variant="outline" onClick={() => setOpen(false)}>
                Cancelar
              </Button>
              <Button onClick={() => reset.mutate()} disabled={reset.isPending}>
                {reset.isPending ? "Restableciendo…" : "Sí, restablecer"}
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
