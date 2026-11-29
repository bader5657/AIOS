# Customer Registration: production activation runbook

Status: PREPARED for Project Owner and administrator use. This document is a
procedure, not an execution record. Nothing here has been run in production.
It grants no authority beyond the approval recorded below; each gate still
needs its own evidence before the next one starts.

Code basis: `main` at `7df4ea765bfe62c8a8603ac3a65ab8ea1bf298ad` (PR #326).
Contract sources: `docs/business/minimum_business_authorization_p1.md` and
`docs/verification/customer-telegram-form-v1.md`.

## Owner decisions recorded (G0)

Recorded from the Project Owner's conversation reply of 2026-11-30 00:03 WIB
(Asia/Jakarta): "Lakukan keduanya saya setujui" ("do both, I approve"), given in
answer to two specific items proposed by the assistant:

1. **Activation scope (G0).** The Owner authorizes preparing and then performing
   production activation of Customer Registration at commit `7df4ea7`, following
   gates G1 to G8 below in order. Authorization is for this capability and this
   commit only; it does not cover material receipts, Brain, Specialists, or any
   other business capability, and it does not replace the per-gate evidence.
2. **Runtime role SQL.** The runtime database role is created by a reviewed,
   tested administrative script in the repository
   (`scripts/admin/customer_registration_runtime_role.sql`, delivered by pull
   request) rather than by ad hoc manual SQL.

The Owner can amend or withdraw either decision. The conversation reply is the
evidence reference; a signed or repository-recorded approval can replace it.

## Current state (verified from the repository)

- Code complete and merged: domain, CustomerDraft/Application, PostgreSQL
  repository, Owner-authorized Telegram registration, `catat pelanggan` form.
- Automated verification: 469 tests passed on disposable PostgreSQL; real
  Telegram E2E on the nonproduction bot passed 30 assertions.
- Not done in production: migrations 0006/0007/0008, runtime role, Owner
  enrollment, runtime configuration, deployment.

## Gates (strictly in order; do not combine)

| # | Gate | Performed by | Evidence required before the next gate |
|---|------|--------------|----------------------------------------|
| G0 | Owner scope statement (recorded above) | Project Owner | Reference above |
| G1 | Back up the production database | VPS administrator | Backup location, size, hash |
| G2 | Apply migrations 0006, 0007, 0008 in order, as schema administrator | VPS administrator | Tables exist; no errors |
| G3 | Create the runtime role with the repository script | VPS administrator | Script output; role has no login yet |
| G4 | Verify the Owner's Telegram numeric ID with a fresh challenge | Owner and administrator | Evidence reference and hash |
| G5 | Enroll the Owner (dry run, then `--apply`) | VPS administrator | `OWNER_ENROLLED`; one `business_owner` row |
| G6 | Set the runtime role password and enable login | VPS administrator | `rolcanlogin = t`; secret stored only on the server |
| G7 | Sync `/opt/aios-src` to `7df4ea7`, configure, restart | VPS administrator | Service active; exactly one poller |
| G8 | Live test by the Owner | Owner | One customer and one audit row match the input |

Keep one record per gate (time, operator, command class, result, evidence
reference). Never paste a DSN, password, token, or raw Telegram ID into a
shared document or chat.

## Procedure notes

**G1.** Take a backup of the PostgreSQL database before any change. Confirm it
can be read back. The migrations are additive, but 0008's down migration drops
phone values, so a backup is the only full rollback.

**G2.** Apply as the schema administrator, never as the runtime role. Migration
0007 states "Apply with a schema-admin role only". 0008 must be applied before
the new application code runs. Inside the PostgreSQL container, for example:

    docker exec -i aios-postgres psql -X -v ON_ERROR_STOP=1 -1 -U aios -d aios \
        < migrations/postgres/0006_create_customers.up.sql
    (repeat for 0007_customer_registration.up.sql, then 0008_customer_phone.up.sql)

**G3.** Run the repository script in a single transaction:

    docker exec -i aios-postgres psql -X -1 -v ON_ERROR_STOP=1 -U aios -d aios \
        < scripts/admin/customer_registration_runtime_role.sql

The script is idempotent. It creates `aios_customer_runtime` as NOLOGIN with no
password, sets `search_path = public`, removes any previous privileges on the
four tables, grants exactly the contract below, and aborts with a rollback if the
resulting role is overprivileged (for example, if PUBLIC has CREATE on schema
`public` or DELETE on a table). It never changes an existing password or LOGIN
setting. Granted privileges:

- USAGE on schema `public`
- SELECT, INSERT, UPDATE on `customers`
- SELECT on `business_owner`, and UPDATE on `last_draft_message_id` only
- SELECT, INSERT, UPDATE on `customer_confirmations`
- SELECT, INSERT on `customer_registration_audit`

**G4 and G5.** Follow `minimum_business_authorization_p1.md`. The bootstrap
command defaults to a dry run. The administrative DSN goes through the
`AIOS_OWNER_BOOTSTRAP_DATABASE_URL` environment variable of that single shell
session, never a command-line argument, and is unset afterwards:

    python scripts/bootstrap_business_owner.py \
        --telegram-user-id <NUMERIC_ID> \
        --verification-evidence '<evidence reference>' \
        --approval-reference '<Owner approval reference>'
    # add --apply only after G0 and G4 evidence exist

A repeated bootstrap fails by design; replacing an Owner needs a separate
reviewed process.

**G6.** In an interactive `psql` session as the administrator, so the password
is hashed client-side and never appears in a log or command line:

    \password aios_customer_runtime
    ALTER ROLE aios_customer_runtime LOGIN;

Store the password only in the server's runtime configuration.

**G7.** Add to `/opt/aios/runtime/config/runtime.env` (values never committed):

    AIOS_CUSTOMER_REGISTRATION_ENABLED=1
    AIOS_CUSTOMER_REGISTRATION_DATABASE_URL=<DSN of aios_customer_runtime>

`aios.service` only checks `TELEGRAM_BOT_TOKEN` and `AIOS_REGISTRY_DATABASE_URL`
before starting, so a mistake in the two new variables is not caught by
`ExecStartPre`. Restart, then read `journalctl -u aios.service -n 100` and
confirm a single poller. The runtime checks the role's privileges in every
transaction and refuses an overprivileged role.

**G8.** From the enrolled Owner's private chat: send `catat pelanggan`, fill
the template, send the confirmation command, and confirm exactly one row in
`customers` and one in `customer_registration_audit` (administrator query).

## Switching off and rollback

- Disable the capability: set `AIOS_CUSTOMER_REGISTRATION_ENABLED=0` (or remove
  it) and restart the service.
- Revoke the Owner: an administrator sets `business_owner.active = FALSE`.
  There is no Telegram revocation endpoint.
- Disable the role: `ALTER ROLE aios_customer_runtime NOLOGIN;`.
- Created customer rows are business data. They are not removed as a
  "technical rollback" without a separate administrative decision.
- `0008_customer_phone.down.sql` drops phone values and needs an explicit
  administrative decision.

## Not covered

Material receipts (Stage 0.33C), Brain, Specialists, orders, products, HPP and
reports. Each needs its own stage and approval.
