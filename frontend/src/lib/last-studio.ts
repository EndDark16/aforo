import { useMemo, useSyncExternalStore } from "react";

/** The studio this browser last signed in to, so the sign-in page can offer it again (audit I1). */
export interface KnownStudio {
  slug: string;
  name: string;
}

const KEY = "aforo:last-studio";
const listeners = new Set<() => void>();

function parse(raw: string | null): KnownStudio | null {
  if (!raw) return null;
  try {
    const value = JSON.parse(raw);
    if (
      value &&
      typeof value.slug === "string" &&
      typeof value.name === "string"
    )
      return { slug: value.slug, name: value.name };
  } catch {
    // A corrupt entry is the same as none.
  }
  return null;
}

function read(): string | null {
  try {
    return window.localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  window.addEventListener("storage", listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

export function lastStudio(): KnownStudio | null {
  if (typeof window === "undefined") return null;
  return parse(read());
}

/** The remembered studio; null on the server and on the first render that hydrates. */
export function useLastStudio(): KnownStudio | null {
  const raw = useSyncExternalStore(subscribe, read, () => null);
  return useMemo(() => parse(raw), [raw]);
}

function write(update: () => void): void {
  try {
    update();
  } catch {
    // Private mode or storage full: remembering is only a convenience.
  }
  listeners.forEach((listener) => listener());
}

export function rememberStudio(studio: KnownStudio): void {
  write(() => window.localStorage.setItem(KEY, JSON.stringify(studio)));
}

export function forgetStudio(): void {
  write(() => window.localStorage.removeItem(KEY));
}
