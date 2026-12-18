import { describe, expect, it } from "vitest";

import { ERROR_MESSAGES, messageFor } from "./errors";

describe("messageFor", () => {
  it("maps API error codes to Spanish messages", () => {
    expect(messageFor("SESSION_FULL")).toBe("La clase está llena.");
  });

  it("falls back to the server detail, then to a generic message", () => {
    expect(messageFor("SOMETHING_NEW", "Detalle")).toBe("Detalle");
    expect(messageFor(undefined)).toBe(ERROR_MESSAGES.INTERNAL_ERROR);
  });

  it("covers every error code the API can return", () => {
    // Every code raised by backend/app (core errors and module domains/services).
    const codes = [
      "ACCOUNT_LOCKED",
      "ALREADY_BOOKED",
      "ALREADY_ON_WAITLIST",
      "BOOKING_WINDOW_CLOSED",
      "CLIENT_BLOCKED",
      "CONFLICT",
      "EMAIL_TAKEN",
      "FORBIDDEN",
      "IDEMPOTENCY_KEY_REQUIRED",
      "IDEMPOTENCY_KEY_REUSED",
      "INTERNAL_ERROR",
      "INVALID_CREDENTIALS",
      "INVALID_STATE_TRANSITION",
      "NOT_FOUND",
      "NO_CREDITS",
      "OFFER_EXPIRED",
      "RATE_LIMITED",
      "SESSION_FULL",
      "SESSION_NOT_BOOKABLE",
      "UNAUTHENTICATED",
      "VALIDATION_ERROR",
      "WAITLIST_NOT_ALLOWED",
    ];
    for (const code of codes) expect(ERROR_MESSAGES[code], code).toBeTruthy();
  });
});
