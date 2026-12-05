# Run MandiMitra

The market service starts empty. Development tests generate synthetic records in an isolated database. Production ingestion requires a reviewed source mapping. The initial marketplace uses indivisible lots, immediate publication by an enrolled seller, and moderator holds with recorded reasons. An award records an accepted offer. Delivery, payment and transport are outside this release.

## Database and API

1. Use Python 3.12 and PostgreSQL 15 or newer, with UTF-8 encoding. Set up separate databases for development, staging and pilot. Set MIGRATION_DATABASE_URL for the schema owner and run `python -m infra.migrate` after installing Python dependencies. The runner applies the SQL files in order with a database lock, transactional history and a checksum for each migration. Back up before migrating an existing installation.
2. Provide a dedicated API login with membership in the non-login role `mandi_request`. The API explicitly changes to this restricted role on every transaction. Only the trusted API may use this login. Keep the `mandi` schema outside Supabase Data API exposed schemas. Do not grant request-role membership to browser clients, ingestion accounts, anon or authenticated Supabase roles.
3. Configure the managed identity provider with confirmed email, the exact portal redirect URL for recovery, and administrator MFA. Users enroll once as a farmer or buyer. Assign admin exclusively through operator-controlled Supabase app_metadata.mandi_role, with AAL2. Use a non-privileged publishable key for identity checks.
4. Export values from the root .env.example into the appropriate process environment. Neither Python nor Gradle automatically loads that example. The API needs DATABASE_URL, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY and WEB_ORIGINS. Use encrypted database connections outside loopback. Terminate HTTPS at a trusted gateway.
5. From the repository root run the following commands.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r services/api/requirements.txt
python -m uvicorn services.api.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

On PowerShell activate with `.venv\Scripts\Activate.ps1`. The versioned contract is available at /openapi.json and the interactive reference at /docs. The liveness endpoint checks the process. Smoke-test /api/v1/markets for database readiness. FastAPI serves no public directory. Set proxy timeouts, request-size and shared rate limits for multi-instance deployment, and disable logging of auth headers, request bodies and sensitive query strings.

## Clients

- Web requires Node 22. In apps/buyer-web run `npm ci`, `npm run build`, `npm run typecheck` and `npm start`. For editing use `npm run dev`. API_ORIGIN points the same-origin API proxy to FastAPI. Set the NEXT_PUBLIC identity settings before building and use the same Supabase project as the API. NEXT_PUBLIC_SUPPORT_EMAIL should be a monitored mailbox.
- Android requires JDK 17, Gradle 8.11.1, Android SDK 35 and build tools 35.0.0. Export TRUSTED_PORTAL, SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY before building for real sign-in. In apps/farmer-android run `gradle :app:assembleDebug :app:lintDebug`. Install app/build/outputs/apk/debug/app-debug.apk on a test device. The origin is a portal serving /api/v1 over HTTPS. Public market lookup may use a manually entered service; authenticated requests require the build-time trusted origin. The app stores public cached prices and explicitly saved account-scoped drafts on the device. Test dictation, read-aloud, connectivity loss, text resizing and TalkBack on target devices.
- Refreshing the web inbox fetches committed data. Chat refreshes history while the conversation is open. In-app notifications persist across push failures. Android can explicitly register for device push when FCM_PROJECT_ID, FCM_APP_ID, FCM_API_KEY and FCM_SENDER_ID were provided at build time. The web client reads persisted in-app notifications. Confirm delivery from a real device before enabling a production claim.

## Prices and forecasting

The OGD candidate API is [Current Daily Price of Various Commodities from Various Markets](https://data.gov.in/apis/9ef84268-d588-465a-a308-a864a43d0070). A keyless request for one record returned HTTP 400 with an authorization error on 5 December 2026. Schema, operational cadence, real coverage and source-specific unit interpretation still need authenticated reconciliation.

A private JSON manifest supplies source, resource, terms (review reference), unit, currency, date_format, markets, commodities and varieties. The markets dictionary maps an upstream `state|district|market` to a three-element canonical name array. The varieties dictionary maps `source commodity|source variety` to the canonical variety. Optional filters scope online retrieval. The synthetic manifest and CSV in services/api/tests/test_platform.py demonstrate the exact shapes. Verify the date format and unit against a permitted sample. Preserve permission and attribution records separately. The import role needs access to the reference, observation, revision and ingestion-run tables and sequences; it does not need access to chats, bids or accounts.

```sh
python -m services.ingestion.import_prices reviewed-manifest.json permitted-export.csv
python -m services.ingestion.fetch_ogd reviewed-manifest.json
python -m services.forecasting.evaluate approved-asof.csv --holdout-start YYYY-MM-DD
python -m services.forecasting.release approved-asof.csv reviewed-model-manifest.json
```

The ingest workflow is disabled by default. After confirming the source cadence and filters, set ENABLE_DAILY_OGD=true, populate the pilot-data environment with OGD_REVIEWED_MANIFEST, OGD_API_KEY and INGEST_DATABASE_URL, and verify that the configured 18:17 UTC schedule matches the approved source policy. Set INGEST_DATABASE_URL and, for the network adapter, OGD_API_KEY. Batch and page runs retain outcomes, row counts and revision history. Inspect rejected rows using their source line and mapping, update the reviewed manifest, and rerun. Repeated rows deduplicate. Retain protected original files and manifest checksums under the approved source terms.

A model release manifest must include approved_by, sha256, source, confirmed_market_date, holdout_start, minimum_evaluations and minimum_coverage. Input identifiers are canonical market/commodity/variety UUIDs, grade and unit for exactly one source segment. The release command compares the candidate against all three baselines on validation and holdout, checks source age and calibration, and records a version and projection using MODEL_DATABASE_URL. Missing observations contribute no invented labels. Model review and holdout thresholds must be fixed before evaluation. Set FORECAST_ENABLED=true only for approved serving. Set it false to withdraw all estimates. Disable a single registry version to withdraw that version. Observed prices remain available.

## Storage and notifications

Create a **private** Supabase Storage bucket named mandi-private. Grant the server identity the least required object permissions, keep STORAGE_SERVICE_KEY in the API environment, and disable anonymous bucket access. Uploads allow JPEG/PNG/WebP, cap input at 5 MiB and 12 MP, re-encode to JPEG, and strip metadata. Inspect orphan objects against committed media references after failed transactions. Apply a reviewed grace period before removing orphans.

For push, provision a separate worker login for push_deliveries, device_tokens and the necessary notification fields. Generate a Fernet key in the secret manager and configure DEVICE_ENCRYPTION_KEY on API and worker. Install `services/notifications/requirements.txt` alongside API dependencies. With Firebase Application Default Credentials configured, run `python -m services.notifications.dispatch` on a schedule. Successful pushes and backoff attempts are recorded per device. Data-only notifications carry an ID and resource reference. Clients must authenticate before loading a protected resource.

## Verification and recovery

```sh
python -m pip install pgserver==0.1.4 ruff==0.12.10 mypy==1.17.1
python -m ruff format --check services
python -m ruff check services
python -m mypy --explicit-package-bases --ignore-missing-imports services
python -m unittest discover -s services/api/tests -v
docker build -f services/api/Dockerfile .
```

Tests start a fresh private PostgreSQL cluster on loopback and assign synthetic identities only inside the test process. Alternatively set MANDI_TEST_DSN to a new isolated test database with role-creation permission. On Linux, after building the web client, install Python Playwright and Chromium and run `python apps/buyer-web/tests/smoke.py`. Ports 3000 and 8000 must be free.

Before a real pilot, record primary and backup incident owners, retention periods, an appeal route, recovery objectives and sign-off. For a restore rehearsal, export a custom-format backup with pg_dump, restore it into a new isolated database with the same extension and non-login role, then verify counts, constraints, RLS with independent accounts, media mappings and object availability. Rehearse re-pointing a staging deployment before cutover. Keep logs free of message contents and private pickup details. The operations plan defines the other incident and release gates.

## Operator response

| Event | First check and action | Recovery evidence |
|---|---|---|
| Feed missing or partial | Inspect /admin/operations and the ingestion run. Verify provider availability, quota, field mappings and last successful source date. Suspend the schedule for schema or credential failures. | Reconcile sampled source records and rerun the same range. Check duplicate and revision counts. |
| Forecast regression | Disable FORECAST_ENABLED or the affected registry version. Compare delayed actuals against the approved holdout report and inspect coverage by segment. | Approve a new checksum, measured interval coverage and reviewed wording before re-enabling. |
| Authentication or exposure incident | Restrict affected services, revoke sessions and keys at their issuers, preserve restricted audit evidence, and identify the affected records. | Rotate credentials across services, retest role and tenant boundaries, and record owner, impact, communication and follow-up. |
| Listing abuse or harassment | Record a report, inspect the target through authorized access, block the participant or apply a moderation hold, and record a reason. | A separate review can lift the hold. Record the resolution, communicate it through the agreed support path, and retain appeal evidence under the published retention policy. |
| Push or chat delivery failure | Check push_deliveries retry counts, revoked tokens and identity configuration. Check the conversation HTTP history with an eligible participant. | Open the persisted notification and protected target after reconnecting. Reprocess only eligible deliveries; notification IDs support deduplication. |
| Database failure | Stop new mutations if commits cannot be confirmed, identify a clean backup and restore to an isolated target. | Compare row counts and private policies, verify object references, smoke-test before cutover, and record measured recovery time. |

For data review, query mandi.ingestion_runs for manifest checksum, requested filters, terms reference and covered observation dates. An optional warn_change_fraction in the reviewed manifest flags excessive changes against the previous compatible modal price. Review these rows before modelling. Query mandi.delayed_forecast_metrics as an operations reader to compare released forecasts against matched subsequent observations; scored counts exclude missing actuals. A zero scored count has null error and coverage.

Account holders can export their private account data and file a deletion or appeal request. Operators review requests under /api/v1/admin/account-requests and record the resolution after applying approved retention and legal-hold rules. A review record by itself does not erase provider identity, backups or storage objects.
