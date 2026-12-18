"use client";

import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useEffect, useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import type { KnownStudio } from "@/lib/last-studio";

/**
 * Pick the studio to sign in to by typing part of its name (audit I1). The chosen studio is
 * shown by name with a "Cambiar" button; nobody needs to know the slug.
 */
export function StudioPicker({
  value,
  onChange,
  error,
}: {
  value: KnownStudio | null;
  onChange: (studio: KnownStudio | null) => void;
  error?: string;
}) {
  const id = useId();
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);

  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(text.trim()), 250);
    return () => window.clearTimeout(timer);
  }, [text]);

  const results = useQuery({
    queryKey: ["public-studios", query],
    queryFn: () =>
      api<KnownStudio[]>(`/v1/public/studios?q=${encodeURIComponent(query)}`, {
        auth: false,
      }),
    enabled: value === null && query.length >= 2,
    staleTime: 60_000,
  });

  if (value) {
    return (
      <div className="space-y-1.5">
        <p className="text-sm font-medium" id={`${id}-label`}>
          Estudio
        </p>
        <div
          className="flex items-center justify-between gap-2 rounded-lg border bg-muted/40 px-3 py-2"
          aria-labelledby={`${id}-label`}
        >
          <span className="min-w-0 truncate font-medium">{value.name}</span>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => {
              onChange(null);
              setText("");
            }}
          >
            Cambiar
          </Button>
        </div>
      </div>
    );
  }

  const options = results.data ?? [];
  const open = query.length >= 2 && !results.isPending;
  const listId = `${id}-list`;
  const choose = (studio: KnownStudio) => {
    onChange(studio);
    setText("");
    setQuery("");
  };

  return (
    <div className="space-y-1.5">
      <Label htmlFor={`${id}-input`}>Estudio</Label>
      <div className="relative">
        <Search
          className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
          aria-hidden
        />
        <Input
          id={`${id}-input`}
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={
            open && options[active] ? `${listId}-${active}` : undefined
          }
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-error` : `${id}-hint`}
          className="pl-9"
          placeholder="Busca tu estudio por nombre"
          autoComplete="off"
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setActive(0);
          }}
          onKeyDown={(e) => {
            if (!open || options.length === 0) return;
            if (e.key === "ArrowDown") {
              e.preventDefault();
              setActive((i) => (i + 1) % options.length);
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              setActive((i) => (i - 1 + options.length) % options.length);
            } else if (e.key === "Enter") {
              e.preventDefault();
              choose(options[active]);
            }
          }}
        />
      </div>
      {open ? (
        options.length > 0 ? (
          <ul
            id={listId}
            role="listbox"
            aria-label="Estudios encontrados"
            className="overflow-hidden rounded-lg border bg-popover"
          >
            {options.map((studio, i) => (
              <li
                key={studio.slug}
                id={`${listId}-${i}`}
                role="option"
                aria-selected={i === active}
                className="cursor-pointer px-3 py-2 text-sm aria-selected:bg-accent"
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => choose(studio)}
              >
                {studio.name}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground" role="status">
            No encontramos estudios con ese nombre.
          </p>
        )
      ) : null}
      {error ? (
        <p id={`${id}-error`} className="text-sm text-destructive">
          {error}
        </p>
      ) : (
        <p id={`${id}-hint`} className="text-sm text-muted-foreground">
          Escribe al menos dos letras del nombre de tu estudio.
        </p>
      )}
    </div>
  );
}
