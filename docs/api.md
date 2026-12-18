# API reference

The interactive reference (Swagger UI) is served by the API at **`/docs`**, and the machine-readable
contract at `/openapi.json`. A copy of the contract is committed as
[`frontend/openapi.json`](../frontend/openapi.json). CI fails when the code and that copy differ, and
the web app's types are generated from it (`npm run gen:api`).

## Conventions

**Base path.** Everything is under `/v1`, except `/health`, `/ready`, `/docs` and the cron
endpoints under `/internal`. The web app reaches the API through its own `/api` prefix
([ADR 0007](adr/0007-next-proxy-first-party-cookies.md)).

**Authentication.**

- **Login:** `POST /v1/auth/login` (or `register`, `register-studio`, `demo/login`) returns a 15-minute
  access token in the body and sets the refresh token as an `HttpOnly` cookie limited to
  `/api/v1/auth` (the path the browser sees through the web app's proxy). A readable companion
  cookie, `aforo_session=1` (path `/`, no secret), tells the web app that a session may exist.
- **Requests:** send `Authorization: Bearer <access token>`.
- **Refresh:** `POST /v1/auth/refresh` rotates the refresh token. Reusing an already rotated token
  revokes the whole family, which forces a new login. A rejected refresh, and a logout, clear both
  cookies.
- **Tenant:** the token carries the studio and the role (`owner`, `coach`, `client`); every query
  runs under that studio's row-level security.

**Idempotency.**

- **Required on:** `POST /v1/bookings`, `POST /v1/purchases` and `POST /v1/waitlist/{entry_id}/accept`.
  Send an `Idempotency-Key: <uuid>` header (marked ⟳ below).
- **Same key and same body:** replays the first response (status and body), including business
  errors.
- **Same key, different body:** `422 IDEMPOTENCY_KEY_REUSED`.
- **Retention:** keys are kept for 24 hours.

**Errors** follow RFC 9457 (`application/problem+json`), with a stable `code`:

```json
{
  "type": "https://aforo.app/problems/session-full",
  "title": "Session is full",
  "status": 409,
  "detail": "This class is full",
  "code": "SESSION_FULL"
}
```

Codes and their usual status:

| Status | Codes |
|---|---|
| 400 | `IDEMPOTENCY_KEY_REQUIRED` |
| 401 | `UNAUTHENTICATED`, `INVALID_CREDENTIALS` |
| 403 | `FORBIDDEN`, `CLIENT_BLOCKED` |
| 404 | `NOT_FOUND` (also for rows of another studio) |
| 409 | `SESSION_FULL`, `ALREADY_BOOKED`, `ALREADY_ON_WAITLIST`, `NO_CREDITS`, `BOOKING_WINDOW_CLOSED`, `SESSION_NOT_BOOKABLE`, `WAITLIST_NOT_ALLOWED`, `OFFER_EXPIRED`, `INVALID_STATE_TRANSITION`, `EMAIL_TAKEN`, `CONFLICT` |
| 422 | `VALIDATION_ERROR`, `IDEMPOTENCY_KEY_REUSED` |
| 423 | `ACCOUNT_LOCKED` |
| 429 | `RATE_LIMITED` (with `Retry-After`) |
| 500 | `INTERNAL_ERROR` |

The web app maps every code to a Spanish message.

**Pagination.** Long lists (clients, purchases, ledger, audit, inbox) use opaque keyset cursors:

- pass `limit` (default 50, max 100);
- if the response has a `next_cursor`, send it back as `cursor` to get the next page.

**Rate limits.** Login, registration and refresh allow 10 requests per minute per IP. The limit is
configurable with `AUTH_RATE_LIMIT_PER_MINUTE`. Five consecutive failed passwords lock that
email in that studio for 15 minutes (`423 ACCOUNT_LOCKED`).

**Time.** Instants are ISO 8601 in UTC. Each studio has an IANA time zone (default
`America/Bogota`), used for schedules and messages. Amounts are whole Colombian pesos (`price_cop`).

## Endpoints


### Identity and sessions

| Method | Path | Summary |
|---|---|---|
| `POST` | `/v1/auth/register-studio` | Create a studio and its owner |
| `POST` | `/v1/auth/register` | Register as a client of a studio (or join it with an existing account) |
| `POST` | `/v1/auth/login` | Sign in to a studio |
| `POST` | `/v1/auth/refresh` | Rotate the refresh cookie and get a new access token |
| `POST` | `/v1/auth/logout` | Revoke the session and clear the cookie |
| `POST` | `/v1/auth/change-password` | Change Password |
| `GET` | `/v1/me` | Profile, studio, role, live balance and block |
| `GET` | `/v1/coaches` | List Coaches |
| `POST` | `/v1/coaches` | Create a coach with a temporary password (shown once) |
| `PATCH` | `/v1/coaches/{coach_id}` | Patch Coach |
| `GET` | `/v1/clients` | List Clients |
| `GET` | `/v1/clients/{client_id}` | Get Client |

### Studio

| Method | Path | Summary |
|---|---|---|
| `GET` | `/v1/studio` | Current studio and its policies |
| `PATCH` | `/v1/studio` | Update studio name, timezone or policies |

### Catalog and schedule

| Method | Path | Summary |
|---|---|---|
| `GET` | `/v1/class-types` | List class types |
| `POST` | `/v1/class-types` | Create Type |
| `GET` | `/v1/class-types/{type_id}` | Get Type |
| `PATCH` | `/v1/class-types/{type_id}` | Patch Type |
| `DELETE` | `/v1/class-types/{type_id}` | Deactivate a class type |
| `GET` | `/v1/schedule-templates` | List Templates |
| `POST` | `/v1/schedule-templates` | Create Template |
| `GET` | `/v1/schedule-templates/{template_id}` | Get Template |
| `PATCH` | `/v1/schedule-templates/{template_id}` | Patch Template |
| `DELETE` | `/v1/schedule-templates/{template_id}` | Deactivate a template (existing sessions are kept) |
| `POST` | `/v1/schedule/generate` | Create sessions from active templates (idempotent) |

### Packages, sales and credits

| Method | Path | Summary |
|---|---|---|
| `GET` | `/v1/packages` | List packages |
| `POST` | `/v1/packages` | Create Package |
| `GET` | `/v1/packages/{package_id}` | Get Package |
| `PATCH` | `/v1/packages/{package_id}` | Patch Package |
| `DELETE` | `/v1/packages/{package_id}` | Deactivate a package (kept for purchase history) |
| `POST` | `/v1/purchases` ⟳ | Register a sale (idempotent) |
| `GET` | `/v1/purchases` | Sales, newest first |
| `GET` | `/v1/me/credits` | My credit lots |
| `GET` | `/v1/me/ledger` | My credit movements |

### Calendar and bookings

| Method | Path | Summary |
|---|---|---|
| `POST` | `/v1/bookings` ⟳ | Book a class (idempotent; never oversells) |
| `GET` | `/v1/bookings/me` | My upcoming and past bookings |
| `POST` | `/v1/bookings/{booking_id}/cancel` | Cancel a booking (on time refunds the credit; late does not) |
| `GET` | `/v1/sessions` | Calendar between two instants |
| `GET` | `/v1/sessions/{session_id}` | Get Session |
| `PATCH` | `/v1/sessions/{session_id}` | Edit capacity, coach, or time (time only without bookings) |
| `POST` | `/v1/sessions/{session_id}/cancel` | Cancel a class: refunds everyone and notifies them |
| `GET` | `/v1/sessions/{session_id}/roster` | Roster |

### Waitlist

| Method | Path | Summary |
|---|---|---|
| `POST` | `/v1/sessions/{session_id}/waitlist` | Join the waitlist of a full class |
| `DELETE` | `/v1/sessions/{session_id}/waitlist` | Leave the waitlist (an open offer passes to the next person) |
| `POST` | `/v1/waitlist/{entry_id}/accept` ⟳ | Accept a waitlist offer (idempotent) |
| `POST` | `/v1/waitlist/{entry_id}/decline` | Decline an offer (same as leaving; the seat goes to the next person) |
| `GET` | `/v1/waitlist/me` | My active waitlist entries |

### Attendance

| Method | Path | Summary |
|---|---|---|
| `POST` | `/v1/sessions/{session_id}/attendance` | Mark attendance: {booking_id: 'attended' | 'no_show'} |

### Reports

| Method | Path | Summary |
|---|---|---|
| `GET` | `/v1/reports/occupancy` | Average occupancy by weekday x hour (4 weeks) |
| `GET` | `/v1/reports/revenue` | Revenue per month (12) and this month per package |
| `GET` | `/v1/reports/no-shows` | No-shows of the last 30 days |
| `GET` | `/v1/reports/expiring-credits` | Credits expiring in 7 days |
| `GET` | `/v1/reports/summary` | Dashboard figures |

### Inbox

| Method | Path | Summary |
|---|---|---|
| `GET` | `/v1/notifications/me` | My demo inbox |

### Audit

| Method | Path | Summary |
|---|---|---|
| `GET` | `/v1/audit` | Audit log (newest first) |

### Demo

| Method | Path | Summary |
|---|---|---|
| `POST` | `/v1/demo/login` | One-click sign-in as a demo client, coach or owner (DEMO_MODE only) |

### Internal jobs

| Method | Path | Summary |
|---|---|---|
| `POST` | `/internal/jobs/{name}` | Run a sweep (cron only, X-Jobs-Secret required) |
| `GET` | `/internal/demo-activity` | Rows people created in the demo studio since a moment (cron only, X-Jobs-Secret required) |

### Operations

| Method | Path | Summary |
|---|---|---|
| `GET` | `/health` | Liveness |
| `GET` | `/ready` | Readiness: database reachable |
