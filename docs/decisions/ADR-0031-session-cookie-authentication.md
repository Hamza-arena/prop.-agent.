# ADR-0031: Use server-side session cookies for the browser API

- **Status:** Accepted as the implementation default under the user's full-authority instruction; SRS owner approval remains pending.
- **Context:** SRS decision A-09 leaves secure session cookies or bearer tokens open. The existing PropAgent web app already uses server-side sessions and permission-version invalidation. The v2.4.3 OpenAPI's `BearerAuth` is explicitly described as an implementation proposal, not an approved decision.

## Options considered

1. Server-side session cookies with CSRF protection. This preserves the existing web behavior, supports immediate revocation/permission-version checks, and keeps credentials out of JavaScript. **Recommended and selected** for the browser-first PropAgent portal.
2. Bearer access/refresh tokens. This may suit independent mobile/API clients, but requires a token rotation/revocation design and changes current behavior.
3. Support both cookie and bearer authentication. This broadens client support but duplicates credential lifecycle and authorization testing before a second client exists.

## Decision

- Use an opaque server-side session cookie for authenticated browser requests. Set `HttpOnly`, `Secure` in production, and `SameSite=Lax`; store/revoke sessions server-side and invalidate them when `permissions_version` changes.
- Require a CSRF token header on state-changing cookie-authenticated operations. Public state-changing authentication flows also require the CSRF token.
- Keep successful login/refresh responses free of bearer and refresh-token fields. Refresh and logout are cookie-authenticated operations and need no JSON body.
- Refine only the working OpenAPI security declarations; preserve the original package file unchanged. The source scheme remains evidence of the unresolved A-09 alternative, while this ADR records the selected technical default.

## Consequences and limits

- This choice follows the existing browser application and supports the existing revocation model. It does not prevent a later separately reviewed mobile-token decision.
- A-09 still needs the product/technical owner approval called for by the baseline. This implementation default is not represented as stakeholder sign-off.
- Route handlers, cookie issuance, CSRF validation, and HTTP security tests remain unimplemented Phase 0 work.
