# 0007. Next.js proxy for first-party cookies

**Status:** accepted

## Context

The web app runs on Vercel and the API on Render, on different domains. The refresh token must
live in an `HttpOnly` cookie, out of reach of JavaScript. Browsers increasingly block third-party
cookies (Safari ITP, Chrome's phase-out), so a cookie set by `aforo-api-5rzb.onrender.com` while the user
is on the Vercel domain may never be sent back.

## Options

1. **Store tokens in `localStorage`.** Works cross-domain, but any XSS can steal a long-lived token.
2. **Cross-site cookie** (`SameSite=None; Secure`) set by the API domain. Blocked by default in
   several browsers.
3. **Custom domain for both** (`app.` and `api.` under one site). Needs a paid domain.
4. **Proxy the API through the web app**: the browser only talks to its own origin. Next.js
   rewrites `/api/*` to `API_URL/*`.

## Decision

Option 4 (`frontend/next.config.ts`, `rewrites`).

- **Tokens:** the refresh cookie is first-party, `HttpOnly`, `Secure`, `SameSite=Lax`, with path
  `/api/v1/auth`. The access token (15 min) lives only in memory.
- **Silent refresh:** the app renews the access token a minute before it expires and after a
  `401`, single flight (one refresh at a time). On page load it restores the session from the
  cookie, but only when the readable `aforo_session` hint cookie is present: JavaScript cannot see
  the `HttpOnly` cookie, and calling `/refresh` for every anonymous visitor would log a `401` in the
  console. The hint holds no secret; it is set and cleared together with the refresh cookie.
- **CORS:** the API's CORS allows only `FRONTEND_ORIGIN`; normal traffic is same-origin and never
  needs it.
- **Content Security Policy:** `connect-src 'self'`, `frame-ancestors 'none'`, no third-party
  origins.
  - Trade-off: Next.js inlines its bootstrap scripts, so `script-src` keeps `'unsafe-inline'`.
  - A nonce-based policy would force every page to render dynamically and drop the static shell
    that makes cold starts bearable on the free tier.
  - XSS exposure stays limited: React escapes output, nothing uses `dangerouslySetInnerHTML`, and
    there is no token in storage to steal.

## Consequences

- Works in every browser without third-party cookies and without a custom domain.
- One extra hop (Vercel → Render) per API call; acceptable for this app.
- The proxy forwards `X-Forwarded-For`, and the API trusts proxy headers so per-IP rate limits see
  the real client.
