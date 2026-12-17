# Security policy

## Reporting a vulnerability

Please **do not open a public issue** for security problems.

Report it privately through GitHub: **Security → Report a vulnerability** on this repository
(GitHub private vulnerability reporting). Include the affected endpoint or file, steps to
reproduce and the impact you expect.

You will get an acknowledgement within 3 business days and a fix or mitigation plan within
14 days for confirmed issues. Fixes ship as PATCH releases (see `CONTRIBUTING.md`, hotfix flow).

## Scope

The public demo (`pulso-demo`) contains only fictitious data and is reset every night.
Testing against it is welcome as long as it does not degrade the service for others
(no load or denial-of-service testing against production).
