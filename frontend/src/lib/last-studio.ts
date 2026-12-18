/** The studio this browser last signed in to, so the sign-in page can offer it again (audit I1). */
export interface KnownStudio {
  slug: string;
  name: string;
}

const KEY = "aforo:last-studio";

export function lastStudio(): KnownStudio | null {
  if (typeof window === "undefined") return null;
  try {
    const value = JSON.parse(window.localStorage.getItem(KEY) ?? "null");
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

export function rememberStudio(studio: KnownStudio): void {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(studio));
  } catch {
    // Private mode or storage full: remembering is only a convenience.
  }
}

export function forgetStudio(): void {
  try {
    window.localStorage.removeItem(KEY);
  } catch {
    // Nothing to forget.
  }
}
