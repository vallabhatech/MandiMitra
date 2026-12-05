# Requirement verification

This matrix tracks the original product requirements against implementation and release evidence. “Tested” describes isolated automated checks. “Integrated” describes a wired path whose external provider still needs acceptance. The development build contains no pilot observations, verified buyers, approved production models or field results.

| Requirement | Original promise | Evidence and outstanding acceptance |
|---|---|---|
| FR-ID-01 | Register and sign in | Integrated — web registration/password recovery, native sign-in, trusted Supabase validation in core.py. Live identity tenant gate. |
| FR-ID-02 | Select preferred language | Implemented — profile locale and local device/browser settings; full cross-client locale acceptance requires device testing. |
| FR-ID-03 | Select user role | Tested — immutable buyer/farmer enrollment; admin role requires trusted metadata and MFA. |
| FR-ID-04 | Profile supports display name, district and language | Tested — /me private projection, field allowlist and RLS. |
| FR-ID-05 | Account recovery | Integrated — provider recovery and password reset; email round trip requires configured sender and redirects. |
| FR-MKT-01 | Search by state, district, mandi, commodity and date | Implemented — references filter by state/district/name; prices filter by UUID/date; web and native search. |
| FR-MKT-02 | Show min/max/modal price when available | Tested — market.py, typed observations and price cards preserve nullable values, units and source. |
| FR-MKT-03 | Show source and last-updated time | Tested — run retrieval timestamps plus observation-date freshness. A real stale-feed drill remains open. |
| FR-MKT-04 | Show historical trend | Implemented — historical API, dated observation plot without interpolated gaps. |
| FR-MKT-05 | Compare multiple mandis | Implemented — same-day comparisons require matching commodity, variety, grade, unit and currency. |
| FR-MKT-06 | Filter variety and grade when available | Implemented — API grade/variety filters and explicit unavailable labels; web search accepts grade, variety, state and district. |
| FR-ML-01 | Estimate short-horizon prices for supported pairs | Gated — release.py, model registry and forecasts endpoint. No approved real segment. |
| FR-ML-02 | Show uncertainty interval | Gated — empirical bounds and coverage evaluation; web Outlook shows estimate, unit, range and date. |
| FR-ML-03 | Display data-quality state | Tested — absent, unapproved or stale release abstains. |
| FR-ML-04 | Compare model to baselines | Tested on fixtures — rolling-origin three-baseline comparison plus trend candidate. Real metrics pending. |
| FR-ML-05 | Explain major forecast drivers | Gated — released estimate carries the actual rolling-slope feature explanation. |
| FR-VCE-01 | Accept voice input for supported intents | Integrated — Android dictation and browser Voice Mitra. Editable query, crop, market, date and selected intent precede search, listing, offers, nearby or help. Device speech and field vocabulary require validation. |
| FR-VCE-02 | Read key prices and instructions aloud | Integrated — Android reads market, date, currency and unit. Device speech and pronunciation require human validation. |
| FR-VCE-03 | Provide text fallback | Implemented — all market lookup and bid decisions have manual controls. |
| FR-VCE-04 | Translate interface and validation messages | Partial — EN/TE/HI resources and web glossary cover core labels. Remaining error/help strings, terminology review and field acceptance are open. |
| FR-VCE-05 | Extract intent from natural-language market query | Implemented for constrained queries — dates and known crop/market names are editable before search. Broader recognition quality requires representative pilot vocabulary. |
| FR-LST-01 | Farmer creates produce listing | Tested — draft-first, validated quantities and public fields; account-scoped local Android drafts. |
| FR-LST-02 | Farmer publishes, edits, pauses or closes own listing | Tested — owner and state guards, optimistic version, moderation hold, publish/pause/close. |
| FR-LST-03 | Buyer searches published listings | Implemented — public projections and crop, location, availability, quantity filters. |
| FR-BID-01 | Buyer submits structured bid | Tested — structured terms, units, currency, expiry, full-lot conversion and retry key. |
| FR-BID-02 | Farmer views bids for own listing | Tested — seller inbox, buyer ownership and RLS. |
| FR-BID-03 | Farmer accepts or declines a bid | Tested — two concurrent accepts return one 200 and one 409, unique accepted index, atomic award. |
| FR-BID-04 | Farmer compares estimated net proceeds | Tested — converted quantity, gross, known cost deductions and unknown-cost list. |
| FR-BID-05 | Eligible bid can be withdrawn or revised | Implemented — update/withdraw guards, expiry projection, bid history trigger, competing offers superseded. |
| FR-COM-01 | Authenticated listing-linked chat | Tested — chats originate from an eligible bid, participant RLS; durable history, polling, retry key and block policy. |
| FR-COM-02 | Notifications for bids and state changes | Integrated — committed in-app notifications, read state, protected offer links, Android registration and FCM outbox. Live delivery awaits device credentials. |
| FR-TRU-01 | Report listing, bid, message or account | Implemented — four target kinds, visibility checks, category and optional description. |
| FR-TRU-02 | Administrator reviews and resolves reports | Tested — MFA-bound admin, resolve reason, actor/time audit and listing moderation holds. |
| FR-TRU-03 | Display verification status | Integrated — explicit check, reviewer and time; accuracy of verification requires an operator process. |
| NFR-PER-01 | Set p95 latency budgets after pilot scale is known; prioritize search and listing screens | Gated — request latency metadata is available. Representative traffic, measured p95 and agreed budgets pending. |
| NFR-AVL-01 | Define MVP service-level objectives before pilot; show degraded states when feeds fail | Gated — dependency errors and offline cache, but no hosted availability history or agreed SLO. |
| NFR-SEC-01 | Enforce authorization server-side and through database policies | Tested locally — role-limited database, RLS, HTTP permissions, image processing, request/rate limits. Independent review and live revocation testing pending. |
| NFR-PRV-01 | Minimize collection, explain usage and define retention/deletion processes | Partial — private projections, self-export, deletion/appeal requests with audited operator review and a configurable support notice. Retention periods, deletion operations, appeal SLA and speech-provider review require an operator. |
| NFR-A11Y-01 | Large touch targets, readable contrast, screen-reader labels, scalable text and non-voice paths | Partial — scalable Compose, HTML labels, focus, 44 px web controls, manual voice fallback and mobile viewport test. TalkBack and field task tests pending. |
| NFR-LOC-01 | Format currency, date, number and unit by locale while retaining canonical stored values | Partial — three locale resources and stored preferences. Web price cards use locale-aware dates and number formats. Full cross-client coverage and reviewer sign-off remain open. |
| NFR-REL-01 | Use retry-safe mutations where feasible and audit important state changes | Tested — transaction rollback, serialization on lot, retry-safe creates/messages, audit trails, migration locking and checksums. |
| NFR-DAT-01 | Validate units, dates, mappings, duplicates and source freshness | Tested on fixtures — reviewed aliases, rejected rows, duplicates, corrections, source date, checksum and freshness. Source owner must reconcile real records. |
| NFR-OBS-01 | Structured logs, error tracking, latency metrics and pipeline health | Partial — structured request IDs/latencies, ingestion runs, push state and admin summary. Production dashboards, alerts and on-call ownership pending. |
| NFR-MNT-01 | Versioned API contracts, migrations, tests and decision records | Implemented — FastAPI OpenAPI, migrations, isolated CI, monorepo and original ADR. |

## Cross-document delivery gates

| Source | Implementation and outstanding evidence |
|---|---|
| Charter and ADR | Native Android, Next.js, FastAPI and PostgreSQL run as distinct components. Farmer/buyer interviews, initial geography/crops, legal terms, locale demand, logistics assumptions, paid product decisions and named owners need real stakeholder evidence. |
| Architecture and database | API, ingestion and forecast processes; versioned schema, request role, private media references, lot-level locking, revision and audit history. Database is the source of truth; clients poll chat. Immediate publication with audited moderator holds is the configured pilot policy. Optional split-lot allocation, weather features, managed queues, replicas and partitioning are deferred design options. |
| Data strategy | OGD pagination and bounded retries, checksum, reviewed aliases, rejects, revisions, older prices retained, rolling-origin/holdout metrics, guarded model publication. Live schema, units, publication delay, terms, duplicate distribution and representative historical coverage remain unverified. Optional reviewed change thresholds flag outliers. The delayed_forecast_metrics view reconciles subsequently observed prices to model outputs. Alert thresholds and operating ownership remain open. |
| API contract | Implemented profile, references, prices/series/compare, forecasts, listings, bids, comparison, threads, messages, reports, notifications and device token routes. Live contract at /openapi.json. Price and published-lot feeds have cursors; other feeds use limits or historical cursors. |
| UX and localization | Search, trade, account and message journeys in both clients; web saved searches and moderation, Android voice, editable query, offline price fallback and local draft. Device accessibility, full localized validation, and interrupted real-network sessions require more acceptance work. |
| Security and privacy | Server and database ownership checks, verified provider identity, admin MFA, image normalization, private bucket, encrypted push tokens, block/report, request budgets and audits. Tenant-level configuration, retention/appeals, security review, key rotation and incident exercise remain pilot gates. |
| Testing and roadmap | Migrations run twice against an isolated database; duplicate import, corrections, authorization, concurrent acceptance, protected chat, forecast leakage/abstention, moderation, token ownership and isolated database restore are covered. A Chromium smoke test exercises the production web build. Field testing and pilot sign-off need real users and devices. |
| Deployment and operations | Docker API build, web build, Android APK, GitHub Actions and opt-in daily feed. Staging/production hosting, private bucket, Firebase identity, alert routing, object-storage restore, RPO/RTO and approval of release are operator-owned. No production deployment is configured. |
| Planned file structure and contribution process | apps, services, supabase, infra and .github follow the documented boundaries. The Android features share a small module. API schema is generated from registered routes. The feature branch is submitted through the repository review workflow. |

## Verification commands

From the root run the Python checks in the [setup guide](13-running-and-release.md). Run the web checks in apps/buyer-web and Gradle tasks in apps/farmer-android. The integration fixture stores no credentials in Git and exercises the actual HTTP routes, policies and transactions. Production performance or price accuracy cannot be inferred from these results.

## Reproduced during implementation

| Check | Result |
|---|---|
| `python -m unittest discover -s services/api/tests -v` | 13 tests passed, including a ten-migration fresh install, migration replay, isolated backup restoration, an incomplete upstream page, cross-user access checks and a concurrent award. |
| `python -m ruff format --check services infra` and `python -m ruff check services infra` | Passed. |
| `python -m mypy --explicit-package-bases --ignore-missing-imports services infra` | Passed. This checks annotated Python code; the separate PostgreSQL integration suite exercises dynamic database rows. |
| `npm ci`, `npm run build`, `npm run typecheck`, `npm audit --omit=dev --audit-level=high` | Production web build and strict TypeScript check passed; production dependency audit reported zero vulnerabilities. |
| `gradle :app:assembleDebug :app:lintDebug` | APK assembled and Android lint completed. Android device, speech, push and assistive-technology acceptance are separate pilot gates. |
| `python apps/buyer-web/tests/smoke.py` | Production web app, FastAPI and PostgreSQL exercised in Chromium at 390 px. Observed-price search, empty results, forecast abstention, public listings and signed-out conversations passed. |
| `docker build -f services/api/Dockerfile .` | Exercised by the GitHub Actions API job. |
