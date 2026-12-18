"use client";

import Link from "next/link";
import {
  Controller,
  type Control,
  type FieldError,
  type FieldValues,
  type Path,
} from "react-hook-form";

import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";

interface PrivacyCheckProps<T extends FieldValues, TOut extends FieldValues> {
  control: Control<T, unknown, TOut>;
  name: Path<T>;
  error?: FieldError;
}

export function PrivacyCheck<
  T extends FieldValues,
  TOut extends FieldValues = T,
>({ control, name, error }: PrivacyCheckProps<T, TOut>) {
  return (
    <div className="space-y-1.5">
      <Controller
        control={control}
        name={name}
        render={({ field }) => (
          <div className="flex items-start gap-2">
            <Checkbox
              id="accept_privacy"
              checked={field.value === true}
              onCheckedChange={(checked) => field.onChange(checked === true)}
              aria-invalid={error ? true : undefined}
            />
            <Label
              htmlFor="accept_privacy"
              className="text-sm leading-snug font-normal"
            >
              <span>
                Autorizo el tratamiento de mis datos personales según la{" "}
                <Link
                  href="/privacidad"
                  target="_blank"
                  className="font-medium text-primary underline-offset-4 hover:underline"
                >
                  política de privacidad
                </Link>{" "}
                (Ley 1581 de 2012).
              </span>
            </Label>
          </div>
        )}
      />
      {error ? (
        <p className="text-sm text-destructive">{error.message}</p>
      ) : null}
    </div>
  );
}
