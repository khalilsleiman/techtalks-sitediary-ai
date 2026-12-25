# SDA-21 | Integration and local readiness

**Phase 2 integrates SDA-20. Hosted deployment remains unverified.** The browser workflow reached Closed without an OpenAI key. The live application used an in-memory substitute for the private bucket. Real R2 access, hosted cookie behavior, proxy identity and the release process still need staging verification.

Reviewed [SDA-21](https://khalilsleiman130.atlassian.net/browse/SDA-21) on 24 December 2026. The clean branch `feature/SDA-21-integration-deployment` and fetched `origin/dev` both started at `e6538ff`, including SDA-16 and SDA-17. On 25 December 2026, merge `a329d02` integrated [PR #19](https://github.com/khalilsleiman/techtalks-sitediary-ai/pull/19) from `origin/dev` at `ed56172` without conflicts. No hosting resources were provisioned.

## Integration map

| Boundary | Contract and evidence |
| --- | --- |
| Browser to FastAPI | The Next.js client builds URLs from `NEXT_PUBLIC_API_URL`, includes credentials on JSON, multipart and download requests, and uses credentialed image previews. The live run used localhost ports 3000 and 8000. The client reads FastAPI's `detail` errors. |
| Sessions and CSRF | Login returns `{user}`. Session restoration returns the user directly. Both expose `X-CSRF-Token` to the allowed origin. React keeps it in memory. The HttpOnly host-only session cookie is backed by PostgreSQL. Session and CSRF token hashes are stored server-side. Idle expiry is 30 minutes and absolute expiry is eight hours. Writes check CSRF before refreshing activity. Logout revokes the session. |
| Projects and permissions | Project creation requires account permission and returns `{project, membership}`. Project, area and member lists are arrays. An active engineer manages areas, existing users and defects. The contractor dashboard limits access to current assignments. Archived projects are read-only. The [RBAC guide](SDA-9.md) describes handover and removal. |
| Defect and repair writes | Registration and edits return defect details. Approval, assignment, repair submission and review wrap results in `data`. Project, area, membership and draft writes use `X-Request-ID`. Approval, assignment, submission and review use `Idempotency-Key`. Versioned writes reject stale versions. The UI reloads current details on conflict. |
| Private evidence | Both upload paths use the bounded multipart parser and image re-encoding. One to five JPEG or PNG files, 10 MiB and 24 megapixels per image. PostgreSQL stores associations and object keys. FastAPI checks access before streaming images. Repair photos are scoped to the submission and defect. The browser needs no R2 credentials. See [photo storage](SDA-11.md) and [repair evidence](SDA-16.md). |
| Audit and reports | The shared transition service records ordered events and advances the defect version. Attempt IDs connect submissions, reviews, evidence and rejection reasons. The engineer-only PDF reads private evidence, assignment details and history. An inaccessible required image fails the export. The existing PDF fonts have limited coverage outside Western European scripts. |
| Optional AI | Generation uses an engineer-selected image and draft description. Generation and manual review remain separate from approval. An empty key returns 503 for generation and leaves the manual workflow available. The Python SDK is still a runtime dependency. No live provider call was made. |
| Database | SQLAlchemy uses psycopg 3. Alembic owns schema creation, including `citext`. The single head remains `9b1e2c3d4f50`. No new migration was needed. |

## Confirmed issues and local fixes

| Finding | Resolution and files |
| --- | --- |
| A fresh checkout could create only an engineer, while project membership requires an existing contractor account. | Added `--contractor` to [create_test_user.py](../backend/create_test_user.py). This account cannot create projects and starts without membership. The existing database name guard, password prompts and no-overwrite behavior remain. |
| The sample reused the development database role for tests. The API accepted the published session secret placeholder. An origin ending in a slash failed exact browser matching. The installed SQLAlchemy rejected the short Postgres scheme. | Updated [backend/.env.example](../backend/.env.example) and [settings](../backend/app/core/config.py). Blank and known sample secrets fail startup. Validation errors hide inputs. A single HTTP(S) origin is normalized and wildcard or path configurations are rejected. Driverless Postgres application URLs select psycopg explicitly. Keep the documented explicit driver for test URLs. |
| FastAPI accepted repair multipart uploads but its OpenAPI operation had no request body. | Shared the upload contract via [defect_uploads.py](../backend/app/api/defect_uploads.py), [repairs.py](../backend/app/api/repairs.py), [repair schema](../backend/app/schemas/repair.py) and [submission service](../backend/app/services/repair_submission.py). The schema now includes required photos, version, optional notes and count limits. |
| Contractor notes were stored and visible in the browser but missing from exported reports. | [Report data](../backend/app/services/report_service.py) and [PDF rendering](../backend/app/services/pdf_report.py) now include escaped notes within each attempt. Existing attempts with no notes remain supported. |
| The sidebar marked available features as coming soon. | Removed obsolete placeholders from [workspace navigation](../frontend/src/components/workspace-layout.tsx) and described the working entry points on the [dashboard](../frontend/src/app/dashboard/page.tsx). |
| Integration checks and documentation | Added [configuration and API checks](../backend/tests/test_integration_config.py), extended [PDF tests](../backend/tests/test_pdf_report.py) and updated the [README](../README.md) and this guide. Ruff sorted one import and normalized formatting in the [SDA-20](SDA-20.md) suite. An AST comparison confirmed identical imports and test bodies after accounting for import order. |

## Phase 2 regression verification

A fresh loopback PostgreSQL 17 cluster ran all 16 migrations on an empty `sitediary_test` database. Alembic reported one head, `9b1e2c3d4f50`. The current revision matched and the schema check found no pending operations. The existing SQLAlchemy reflection warning remained.

The explicit `python -m pytest -v tests/test_e2e_lifecycle.py` run passed all six cases with one TestClient deprecation warning. The module disables AI for every case. The complete API scenario uses authenticated requests and real database writes with an in-memory bucket. It checks seven ordered audit events from Draft through Approved, Assigned, Repair submitted, Rejected, Repair submitted and Closed. Both attempts remain available, the original photograph is unchanged and the parsed PDF contains three images, both attempt labels, the rejection reason and final decision. Contractor approval and review attempts were denied.

The full backend run passed 346 tests with no skips and one Starlette TestClient deprecation warning. The six lifecycle cases are included in that total. A clean `npm ci`, ESLint, Next.js type generation, TypeScript and production build passed. All 12 existing Chrome regressions passed against the production build with intercepted API requests. Both npm audits reported zero vulnerabilities.

Ruff lint passed and all eleven Python files changed against dev passed formatting. The four unrelated formatting differences listed below remain.

## Phase 1 local verification

Used Python 3.12.16, PostgreSQL 17, Node 24.21.0, npm 11.19.0, the existing development dependencies and the production Next.js build. A fresh loopback-only PostgreSQL cluster separated the test suite, UI exercise and account setup check. The temporary Next.js, FastAPI and PostgreSQL services were stopped. No existing development database was used.

| Executed check | Result |
| --- | --- |
| `python -m pytest -rs --tb=short` | **345 passed, zero skipped, one warning**. Starlette 1.11.1 warns about TestClient's use of httpx 0.29.0. Evaluate the test transport upgrade separately. |
| `python -m alembic heads`, test upgrade, current and check | Fresh upgrade passed. Downgrade to `f13c28d93e92` and return to head passed in the disposable test database. One current head and no detected schema drift. SQLAlchemy emitted the existing `dialect_options` reflection warning. |
| `python -m ruff check .` and formatting | Lint passed. All ten changed Python files passed formatting. Repository-wide formatting still flags four unchanged files in rate limiting, defect service, workflow and migration `a9f24a054cc8`. |
| Frontend | `npm run lint`, `npx tsc --noEmit` and `npm run build` passed. The follow-up repeated these checks after a clean `npm ci`. Updated the development-only cross-spawn and minimatch dependency trees in [the lockfile](../frontend/package-lock.json). Both `npm audit` and `npm audit --omit=dev` then reported zero vulnerabilities. |
| Existing browser suite | All 12 intercepted tests passed in Edge during Phase 1 and again in Chrome on the updated lockfile with `node --test --test-concurrency=1 tests/browser/*.cjs`. |
| Workflow syntax | actionlint 1.7.12 reported zero errors in both workflows. Optional ShellCheck and Pyflakes integrations were unavailable locally. |
| Account helper | Both creation modes and repeat runs succeeded in the separate empty database. Only the engineer could create projects and neither account received automatic membership. |
| Git | Environment files are ignored. Only the example dotenv files are tracked. No live credentials were supplied. Historical secrets scanning remains outstanding. |

### One-off live browser walkthrough

Headless Edge drove the actual frontend with separate engineer and contractor sessions against FastAPI and PostgreSQL. Synthetic accounts and the repository's in-memory S3 client were the fixtures. No application API routes were intercepted. No new automated lifecycle suite was added.

1. Signed in and reloaded both sessions. Created a project, site area and contractor membership through the UI. Registered a defect with an inspection image.
2. Requested an optional observation without a key. The API returned 503 and the UI offered manual continuation. Approved and assigned the defect successfully.
3. Submitted a repair photograph and notes. Rejected it as the engineer. Confirmed the contractor saw the reason, submitted new evidence and verified the second repair as the engineer. The contractor saw Closed.
4. Checked seven history entries in order, including both submissions, rejection and closure. Downloaded the engineer PDF and inspected it with pypdf. Three pages contained three images, the correct project, reference, location, description, actors, both repair notes, rejection reason and final decision.
5. Confirmed 403 for a contractor PDF request and a project write missing CSRF. Logout returned 204 and subsequent session restoration returned 401. The backend suite also checked credentialed preflight, disallowed origins, CSRF exposure and secure cookie attributes over the HTTPS test client.

## Environment inventory

No backend dotenv file, frontend local dotenv file or matching application settings were present in the workspace shell before temporary overrides. Hosted settings were not inspected. The following names were absent. Defaults and deployment-only settings are separated to avoid treating optional configuration as a blocker.

| Purpose | Names only |
| --- | --- |
| Application startup and browser build | `DATABASE_URL`, `SESSION_SECRET`, `NEXT_PUBLIC_API_URL` |
| Explicit environment settings with defaults | `FRONTEND_ORIGIN`, `COOKIE_SECURE` |
| Isolated tests only | `TEST_DATABASE_URL` |
| Real private evidence storage | `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME` |
| Optional AI | `OPENAI_API_KEY`, `OPENAI_MODEL` |
| Hosting and proxy configuration | `PYTHON_VERSION`, `FORWARDED_ALLOW_IPS` |

Only the API origin belongs in the browser bundle. Supply backend secrets through the host's secret manager. Keep credentials, cookies, CSRF values, evidence, connection strings and uploaded bodies out of logs. Use separate secrets, database and bucket per environment. Plan session invalidation when rotating the CSRF derivation secret.

## Temporary staging without a custom domain

Use a stable Vercel staging hostname. The browser calls its own origin for both pages and API requests. The [Next.js configuration](../frontend/next.config.ts) declares one [external rewrite](https://vercel.com/docs/routing/rewrites) for Vercel. No API route, middleware function or upload parser runs on the frontend.

| Setting | Staging configuration |
| --- | --- |
| Vercel project | Next.js with root `frontend`. Scope these build settings to the trusted staging branch. |
| `NEXT_PUBLIC_API_URL` | `/api` |
| `RENDER_API_URL` | Replace `YOUR_RENDER_API_URL` with the canonical Render HTTPS origin, such as `https://your-service.onrender.com`. No credentials, path, query or fragment. Never point this at Vercel. |
| Render `FRONTEND_ORIGIN` | The exact HTTPS Vercel staging origin, without `/api`. No wildcard credentialed CORS. |
| Render `COOKIE_SECURE` | `true`. Keep existing backend secrets and private storage settings on Render only. |

When authorized, release the FastAPI cache fallback on Render and rebuild Vercel with both settings. The upstream is build configuration and may appear in routing metadata. Never put tokens in it. Only use a trusted staging deployment with synthetic data. A rewrite does not make the Render URL private or authorize the caller. CORS does not restrict server-to-server requests. Keep session, CSRF, membership and role checks on FastAPI. Confirm the Vercel and Render forwarding chain before enabling proxy trust or relying on per-IP login limits.

The [API client](../frontend/src/lib/api.ts) already joins a relative base to unprefixed endpoints. For example, `/api/auth/me` reaches `/auth/me` and `/api/defects/d/photos/p?retry=1` reaches `/defects/d/photos/p?retry=1`. Pages such as `/projects` stay on Next.js. Keep the upstream at the domain root. Use exact FastAPI paths to avoid slash redirects. A rewrite leaves the browser URL intact. An upstream redirect can send a client outside the proxy or to a frontend page. Treat any unexpected 3xx or Render `Location` on an API call as a failed staging check.

The browser associates the host-only, HttpOnly, Secure, SameSite=Lax session cookie with the Vercel hostname. Its existing path is `/`, so requests to that host can carry it outside the API path too. Keep logs redacted, avoid unrelated proxies on this host and sign in again after changing hosts. Preserve credentialed requests, the CSRF response header on login and restoration, the CSRF write header, request IDs and idempotency keys. Private previews use credentialed, unoptimized images. PDF downloads use the same API helper and a local blob URL.

### Limits and hosted verification

- [Vercel Function limits](https://vercel.com/docs/functions/limitations) describe function invocations. The direct external rewrite avoids that function hop. No guaranteed external rewrite upload ceiling was established from the [routing documentation](https://vercel.com/docs/routing/rewrites). FastAPI accepts up to five JPEG or PNG files of 10 MiB each, with a total multipart cap of 50 MiB plus 128 KiB. Verify the full path before relying on this maximum.
- Vercel documents a [120-second external origin response timeout](https://vercel.com/docs/errors/router_external_target_error). Test slow uploads, cold starts and PDF generation. On an uncertain write, reload current state and reuse the original idempotency key only for an identical retry.
- Vercel can cache upstream responses based on their headers. The route requests browser and CDN `no-store`. Local Next.js did not consistently apply route headers to external responses, so FastAPI also supplies `Cache-Control: no-store` when absent, including handled errors. Do not enable a cache override for this route.

Before accepting staging, use separate browser profiles and synthetic evidence.

1. Inspect `/api/health`, login, refresh and logout. Confirm the browser stays on Vercel, the upstream sees one stripped prefix, queries survive and UI routes still load. Check cookie attributes, CSRF header exposure, logout expiration and a subsequent 401.
2. Confirm a write without CSRF is denied. Check request IDs, identical retries and contractor access denials. Confirm no sensitive response is a CDN cache hit, including errors. Switch users and check that previous private content cannot be retrieved.
3. Register and approve a defect, assign a contractor, submit, reject, resubmit and verify. Inspect multipart boundaries, original and repair previews, seven events and both attempts. Check download status, PDF media type, attachment disposition and embedded images. Verify private R2 access and denial independently.
4. Test a small file, a file above 4.5 MB, a near-limit batch and an oversized rejection. Record 413s, redirects, timeouts and the rejecting hop without logging cookies or bodies. Stop promotion on truncation, unexpected redirects, missing headers or cross-user data.
5. To revert, restore the previous compatible build and origin settings. For local use set `NEXT_PUBLIC_API_URL=http://localhost:8000` and omit `RENDER_API_URL`. A direct URL disables the rewrite. For hosted direct access use the sibling-domain design below. Rebuild after changing either URL.

### Local proxy evidence

Run `node --test tests/staging-proxy.mjs` from `frontend` on Node 24. Three routing tests passed. Lint, type generation, TypeScript and production builds passed for both URL modes. All 12 intercepted Chrome regressions passed in direct mode. The backend suite passed 349 tests with one TestClient warning.

For a local proxy build, set `NEXT_PUBLIC_API_URL=/api` and `RENDER_API_URL=http://127.0.0.1:8000` with FastAPI on that port. Loopback HTTP is for local checks only. An Edge walkthrough used a separate loopback port, real FastAPI and PostgreSQL, synthetic accounts and in-memory storage. All 83 observed API responses carried `no-store`. The two-role workflow completed with secure cookies, no redirects or doubled prefixes, a 6,730,780-byte inspection PNG, seven events and an 8,409,262-byte three-page PDF with three images. Contractor PDF access and a missing-CSRF write returned 403. These results cover local routing. Hosted Vercel, Render and live R2 remain unverified.

## Deployment blockers and architecture

**For direct production access, use HTTPS sibling domains under one controlled registrable domain.** Serve Next.js on Vercel at `app.example.com` and FastAPI on Render at `api.example.com`. Have the browser call FastAPI directly. Keep PostgreSQL on Render's private network in the API region and let only the backend use R2. These hostnames are illustrative.

- **Browser boundary.** The provider defaults on unrelated sites would make API fetches cross-site. The current host-only `SameSite=Lax` cookie does not accompany cross-site fetches. Even `SameSite=None; Secure` depends on browser third-party cookie policy. Keep Lax, HttpOnly, Secure and the host-only cookie on sibling HTTPS domains. They are same-site but cross-origin. Keep exact credentialed CORS, the exposed CSRF response header, token checks and request IDs. A wildcard or an arbitrary preview URL must not receive authenticated access. See [MDN cookies](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie) and [credentialed CORS](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS).
- **Ingress and throttling.** Login counts every attempt against five per normalized account and twenty per client IP per minute in each API process. The app uses `request.client.host`. Without verified proxy handling, many users may share a proxy identity. Trusting arbitrary forwarded values makes the limit unreliable. Confirm Render's actual ingress peers and header handling before enabling [Uvicorn proxy trust](https://uvicorn.dev/settings/). Never use wildcard trust. Verify with two independent clients in staging. If the chain cannot be established, require trusted edge enforcement before release. Counters reset on restart and are separate per worker or replica. Use shared throttling before scaling, including upload and AI limits.
- **Storage and capacity.** No live bucket, hosted upload, large PDF or production load test ran. Keep the browser upload path direct to Render. A batch can reach 50 MiB plus multipart overhead, above [Vercel Function body limits](https://vercel.com/docs/functions/limitations). Verify ingress size and timeout limits, temporary disk, image processing memory, PDF memory and database connection use under concurrent work. The API streams private images but builds PDFs in memory.
- **Operations.** `GET /health` reports process liveness only. It does not establish database connectivity, schema version or storage availability. Require separate readiness probes or release checks. Agree on backups and restore drills, access provisioning, data retention, monitoring, redaction and a rollback owner. The development account helper is unsuitable for hosted provisioning.

## Continuous integration

[Backend CI](../.github/workflows/backend-ci.yml) retains Python 3.12, PostgreSQL 17, the isolated test migration and full pytest suite. Ruff lint covers the backend. PR formatting compares changed Python files with the merge base so the four existing differences elsewhere do not block unrelated work. Alembic must have exactly one head and the upgraded schema must match the models.

[Frontend CI](../.github/workflows/frontend-ci.yml) installs the lockfile with Node 24, runs ESLint, generates Next.js route types and runs TypeScript and serves a production build to the existing Chrome regressions. The first clean runner lacked the generated `LayoutProps` definition that was already present locally. Run `npx next typegen` before `npx tsc --noEmit` on a fresh checkout. The runner supplies Chrome. Playwright Core 1.66.1 installs outside the checkout. These tests intercept requests to the local API origin. The build requires access to the package registry and any external font assets.

Both workflows run on pull requests including drafts targeting dev and on pushes to dev and main. They use read-only repository access and require no hosted application secrets. Confirm required checks in branch protection separately. Review dependency pinning, secret scanning and the existing ESLint 9 deprecation before release.

The full pytest job discovers all six [lifecycle cases](../backend/tests/test_e2e_lifecycle.py). Run that module separately for focused diagnosis. Its API scenario complements the intercepted Chrome tests.

## Example staging settings

Use each block in its own service. Replace the reserved domains and populate required blank fields through the hosting secret manager. Keep staging isolated from production and preview builds.

**Vercel frontend** (build time)

```dotenv
NEXT_PUBLIC_API_URL=https://api.example.com
```

**Render API** (runtime and migration environment)

```dotenv
PYTHON_VERSION=3.12.16
FRONTEND_ORIGIN=https://app.example.com
COOKIE_SECURE=true
DATABASE_URL=
SESSION_SECRET=
R2_ACCOUNT_ID=
R2_ACCESS_KEY_ID=
R2_SECRET_ACCESS_KEY=
R2_BUCKET_NAME=
# Optional. Leave unset for manual operation.
# OPENAI_API_KEY=
# OPENAI_MODEL=gpt-4.1-mini
# Set only after confirming trusted ingress addresses.
# FORWARDED_ALLOW_IPS=
```

Confirm runtime availability before using this example. Supply the private PostgreSQL URL and a unique high-entropy session secret. Grant the API only the object permissions needed for uploads, reads and cleanup in its own private bucket. Leave public bucket domains disabled. The browser reads photos through authenticated API routes, so no public R2 CORS rule is needed.

## Remaining Jira acceptance criteria

| Jira scope | Readiness status |
| --- | --- |
| Next.js communication, PostgreSQL and migrations, authentication and RBAC, complete defect workflow, history and PDF, optional AI fallback | Verified locally. Hosted validation is outstanding. |
| Private photograph storage | Integrated and exercised through the in-memory bucket. Real R2 permissions, privacy, retention and recovery remain unverified. |
| Secure environment and excluded secrets | Local ignore rules and startup validation checked. Hosted secret configuration, log review and rotation remain open. |
| Deployability on the selected platforms | Local production build passed. Hosting, DNS, HTTPS, proxy behavior, database connectivity and release rehearsal remain open. |
| Automated pull-request checks | Both workflows include the integrated branch. Verify the latest [PR #18 checks](https://github.com/khalilsleiman/techtalks-sitediary-ai/pull/18/checks) before promotion. |
| README setup, deployment and limitations | Updated locally. Record real staging outcomes and approved operational decisions after deployment. |

## Deployment sequence for a later authorized phase

1. Agree on a staging domain, region, approved resources and release revision. Use separate staging and production environments. Configure the [Vercel domain](https://vercel.com/docs/domains/working-with-domains/add-a-domain) and [Render domain](https://render.com/docs/custom-domains) with their recommended DNS records. Verify TLS and redirects.
2. Prepare a [private R2 bucket](https://developers.cloudflare.com/r2/buckets/public-buckets/) with public access disabled and a [bucket-scoped token](https://developers.cloudflare.com/r2/api/tokens/). Configure all four R2 settings on the API only. Verify authenticated put, read and failed-upload cleanup with synthetic data, plus anonymous denial.
3. Prepare [Render PostgreSQL](https://render.com/docs/postgresql-creating-connecting) in the API region. Restrict external access, use the internal URL, confirm [citext](https://render.com/docs/postgresql-extensions) and migration privileges, and separate runtime and migration permissions where possible. Check backup and restore before using any existing data.
4. Configure a [Render web service](https://render.com/docs/web-services) rooted at `backend`. Pin an approved [Python 3.12 patch](https://render.com/docs/python-version), install with `python -m pip install -r requirements.txt`, and configure the database URL, random session secret, exact HTTPS frontend origin and secure cookies. Leave AI disabled initially. Do not set a test database URL on the production service.
5. Run `python -m alembic heads`, `python -m alembic upgrade head`, `python -m alembic current` and `python -m alembic check` once in the release environment. Use a [pre-deploy command](https://render.com/docs/deploys) if available on the approved plan, otherwise a controlled one-off migration. Do not migrate from each worker. Stop on drift or an unexpected revision.
6. Start with `python -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --no-proxy-headers` for isolated diagnostics. For release, replace the last flag with `--proxy-headers` and configure `FORWARDED_ALLOW_IPS` only after validating the trusted chain and rate-limit behavior. Confirm health, database and storage independently.
7. Configure [Vercel's project root](https://vercel.com/docs/monorepos) as `frontend`, select Next.js, install with `npm ci` and build with `npm run build`. Set the public API URL to the canonical HTTPS API origin before building. [Next.js embeds public variables at build time](https://nextjs.org/docs/app/guides/environment-variables). Rebuild after changes.
8. Provision synthetic staging identities through an approved process. Repeat the browser walkthrough, access denials, session expiry, CORS, conflict recovery, private image access, maximum upload and PDF checks. Check redirects, proxy behavior and log redaction. Record evidence and a rollback plan before any production promotion. Do not use a destructive migration downgrade as a default rollback.

## Rollback rehearsal and release gates

1. Before migration, record the last healthy frontend and API revisions, build-time API origin, runtime configuration references, database revision and tested recovery point. Verify that the prior API can use the proposed schema. Rehearse restoration into a separate database and check image references against protected bucket data.
2. Halt promotion on failed migrations, schema drift, unexpected authorization results, missing evidence or increased error rates. Pause writes if data integrity is uncertain. Preserve logs with sensitive values redacted.
3. For compatible schemas, restore the previous compatible app pair using [Vercel rollback](https://vercel.com/docs/instant-rollback) and [Render rollback](https://render.com/docs/rollbacks) or redeploy the recorded revisions. Check environment settings independently. Keep a compatible API available throughout the frontend switch.
4. If the previous API cannot read the schema, keep writes paused and prepare a reviewed forward fix. For data loss, obtain explicit recovery approval, restore to an isolated instance, reconcile post-backup writes and evidence keys, and validate before switching traffic. Never overwrite the original database or delete evidence during rollback.
5. Recheck HTTPS, login and session restoration, CSRF denial, role boundaries, image reads, a synthetic write, history and PDF. Verify revision and error rates before resuming traffic. Record the recovery outcome and owner.
