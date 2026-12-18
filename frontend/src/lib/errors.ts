/** Spanish (Colombia) messages for the API's problem+json error codes. */
export const ERROR_MESSAGES: Record<string, string> = {
  ACCOUNT_LOCKED:
    "Demasiados intentos fallidos. Intenta de nuevo en 15 minutos.",
  ALREADY_BOOKED: "Ya tienes una reserva en esta clase.",
  ALREADY_ON_WAITLIST: "Ya estás en la lista de espera de esta clase.",
  BOOKING_WINDOW_CLOSED:
    "Esta clase no está abierta para reservas en este momento.",
  CLIENT_BLOCKED: "Tu cuenta está bloqueada temporalmente por inasistencias.",
  CONFLICT: "Ese dato ya existe. Prueba con otro.",
  EMAIL_TAKEN: "Ese correo ya está registrado.",
  FORBIDDEN: "No tienes permiso para hacer esto.",
  IDEMPOTENCY_KEY_REQUIRED:
    "No se pudo procesar la solicitud. Recarga la página.",
  IDEMPOTENCY_KEY_REUSED:
    "Esta solicitud ya se procesó con otros datos. Recarga la página.",
  INTERNAL_ERROR: "Algo salió mal de nuestro lado. Intenta de nuevo.",
  INVALID_CREDENTIALS: "Estudio, correo o contraseña incorrectos.",
  INVALID_STATE_TRANSITION: "Esta acción ya no está disponible.",
  NETWORK_ERROR: "No hay conexión con el servidor. Revisa tu internet.",
  NOT_FOUND: "No encontramos lo que buscas.",
  NO_CREDITS: "No tienes créditos disponibles. Compra un paquete en recepción.",
  OFFER_EXPIRED: "La oferta de cupo ya venció.",
  RATE_LIMITED: "Demasiadas solicitudes. Espera un momento e intenta de nuevo.",
  SESSION_FULL: "La clase está llena.",
  SESSION_NOT_BOOKABLE: "Esta clase no admite reservas.",
  UNAUTHENTICATED: "Tu sesión expiró. Vuelve a ingresar.",
  VALIDATION_ERROR: "Revisa los datos del formulario.",
  WAITLIST_NOT_ALLOWED: "Hay cupos libres: puedes reservar directamente.",
};

export function messageFor(
  code: string | undefined,
  fallback?: string,
): string {
  return (
    (code && ERROR_MESSAGES[code]) || fallback || ERROR_MESSAGES.INTERNAL_ERROR
  );
}
