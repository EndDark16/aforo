import { z } from "zod";

// Normalize first, then validate: a pasted " Ana@Example.com " must be accepted.
const email = z
  .string()
  .trim()
  .toLowerCase()
  .pipe(z.email("Escribe un correo válido"));
const password = z
  .string()
  .min(10, "Mínimo 10 caracteres")
  .max(128, "Máximo 128 caracteres");
const slug = z
  .string()
  .trim()
  .toLowerCase()
  .regex(
    /^[a-z0-9](?:[a-z0-9-]{1,46}[a-z0-9])$/,
    "Usa de 3 a 48 letras minúsculas, números o guiones",
  );
const fullName = z.string().trim().min(2, "Escribe tu nombre").max(120);
const phone = z
  .string()
  .trim()
  .max(30)
  .optional()
  .transform((value) => (value ? value : null));

export const loginSchema = z.object({
  studio_slug: slug,
  email,
  password: z.string().min(1, "Escribe tu contraseña"),
});

export const registerClientSchema = z.object({
  studio_slug: slug,
  full_name: fullName,
  email,
  phone,
  password,
  accept_privacy: z.literal(true, {
    error: "Debes aceptar la política de tratamiento de datos",
  }),
});

export const registerStudioSchema = z.object({
  studio_name: z
    .string()
    .trim()
    .min(2, "Escribe el nombre del estudio")
    .max(120),
  studio_slug: slug,
  full_name: fullName,
  email,
  phone,
  password,
  accept_privacy: z.literal(true, {
    error: "Debes aceptar la política de tratamiento de datos",
  }),
});

export const changePasswordSchema = z
  .object({
    current_password: z.string().min(1, "Escribe tu contraseña actual"),
    new_password: password,
    confirm: z.string(),
  })
  .refine((v) => v.new_password === v.confirm, {
    path: ["confirm"],
    message: "Las contraseñas no coinciden",
  })
  .refine((v) => v.new_password !== v.current_password, {
    path: ["new_password"],
    message: "Usa una contraseña nueva",
  });

export function slugify(text: string): string {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .slice(0, 48)
    .replace(/^-+|-+$/g, "");
}
