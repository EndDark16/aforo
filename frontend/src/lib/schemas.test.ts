import { describe, expect, it } from "vitest";

import {
  changePasswordSchema,
  loginSchema,
  registerClientSchema,
  slugify,
} from "./schemas";

describe("slugify", () => {
  it("strips accents and joins words with dashes", () => {
    expect(slugify("Pulso Studio (demo)")).toBe("pulso-studio-demo");
    expect(slugify("  Árbol  Fitness Bogotá ")).toBe("arbol-fitness-bogota");
  });

  it("never ends with a dash after truncating to 48 characters", () => {
    // Regression: truncation happened after trimming dashes, leaving an invalid trailing "-".
    const slug = slugify(`${"a".repeat(47)} studio`);
    expect(slug).toBe("a".repeat(47));
    expect(loginSchema.shape.studio_slug.safeParse(slug).success).toBe(true);
  });
});

describe("form schemas", () => {
  it("normalizes email and slug on login", () => {
    const parsed = loginSchema.parse({
      studio_slug: " Pulso-Demo ",
      email: " Ana@Example.COM ",
      password: "x",
    });
    expect(parsed).toEqual({
      studio_slug: "pulso-demo",
      email: "ana@example.com",
      password: "x",
    });
  });

  it("requires privacy consent (Ley 1581) to register", () => {
    const base = {
      studio_slug: "pulso-demo",
      full_name: "Ana Pérez",
      email: "ana@example.com",
      password: "una-clave-larga",
    };
    expect(
      registerClientSchema.safeParse({ ...base, accept_privacy: false })
        .success,
    ).toBe(false);
    const ok = registerClientSchema.parse({
      ...base,
      phone: "",
      accept_privacy: true,
    });
    expect(ok.phone).toBeNull();
  });

  it("rejects short, reused or mismatched new passwords", () => {
    const issues = (value: Record<string, string>) =>
      changePasswordSchema
        .safeParse(value)
        .error?.issues.map((i) => i.path.join(".")) ?? [];
    expect(
      issues({
        current_password: "a",
        new_password: "corta",
        confirm: "corta",
      }),
    ).toContain("new_password");
    expect(
      issues({
        current_password: "a",
        new_password: "nueva-clave-1",
        confirm: "otra-clave-1",
      }),
    ).toContain("confirm");
    expect(
      issues({
        current_password: "misma-clave-1",
        new_password: "misma-clave-1",
        confirm: "misma-clave-1",
      }),
    ).toContain("new_password");
    expect(
      issues({
        current_password: "vieja",
        new_password: "nueva-clave-1",
        confirm: "nueva-clave-1",
      }),
    ).toEqual([]);
  });
});
