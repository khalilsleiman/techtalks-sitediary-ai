# SiteDiary AI — Defect Inspection & Reporting

**TechTalks | November 2026 | Python Development Internship**

SiteDiary AI helps engineers document construction defects, keep inspection photographs private and correct drafts as site conditions change.

**Available in this integration** — Sign in, restore a session, create projects and site areas, manage project members, register defects with photographs, view the register, edit drafts and reload newer versions after a conflict. Engineers can request optional AI observations, review draft text and approve defects. Engineers can also [assign and reassign contractors](docs/SDA-14.md). The audit timeline follows each defect from creation through repair review and closure. Contractors can open [My assignments](docs/SDA-15.md) to review their work across projects and [submit repair evidence](docs/SDA-16.md) for assigned and rejected defects.

Engineers can [verify or reject submitted repairs](docs/SDA-17.md). Engineers can download an individual PDF from defect details. The inspection workflow runs without an AI key.

## 1. Project Team

| Active team member | Role |
|---|---|
| Hadi Faraj | Team Leader and Developer |
| Karim Kanaan | Developer |
| Asaad Nassar | Developer |

Khalil Sleiman is a former team leader and contributor. He authored the original authentication, CSRF and documentation changes in [PR #8](https://github.com/khalilsleiman/techtalks-sitediary-ai/pull/8).

### Development Approach

The team uses **feature-based development**. Each developer handles the following areas for their assigned features.

- Frontend interfaces
- Backend APIs and business logic
- Database integration
- Testing and validation
- Feature documentation

All developers collaborate on shared components, integration, code reviews, and troubleshooting.

See [Feature ownership](docs/FEATURE_OWNERSHIP.md) for the sprint planning table.

## 2. Technology Stack

| Component | Technology |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript 5, Tailwind CSS 4 |
| Backend | Python 3.12, FastAPI, Uvicorn |
| Database | PostgreSQL 17 |
| ORM | SQLAlchemy 2 |
| Database migrations | Alembic |
| Authentication | PostgreSQL-backed server-side sessions |
| Password hashing | Argon2id |
| File storage | Cloudflare R2 |
| Backend testing | pytest, HTTPX, Ruff |
| Frontend checks | ESLint, TypeScript, Next.js build |
| Browser regression | Playwright Core with Edge or Chrome |

The backend uses the OpenAI SDK for optional observations. ReportLab generates individual defect PDFs.

## 3. Repository Structure

```text
backend/
  app/                FastAPI routes, shared dependencies, models, schemas and services
  migrations/         Alembic environment and revision history
  tests/              PostgreSQL fixtures, API and service regressions
  alembic.ini         Migration configuration
  create_test_user.py Local engineer and contractor accounts
  requirements.txt    Runtime dependencies
  requirements-dev.txt Runtime and development dependencies
frontend/
  src/                Next.js pages, components and API client
  public/             Static assets
  package.json        Commands and dependencies
  package-lock.json   Locked npm dependency tree
docs/                 Ownership, SDA-9 through SDA-21 guides and screenshots
tests/browser/        Browser regression suites
.github/workflows/    Backend and frontend CI
setup.ps1             Windows dependency installer
```

## 4. Prerequisites

Use Git, Windows PowerShell, Python **3.12**, Node.js **22 LTS** or compatible with npm, and PostgreSQL **17**. Start the local database service. Add the PostgreSQL command line tools to PATH if using `psql`.

```powershell
git --version
python --version
node --version
npm --version
psql --version
```

The setup script uses the first `python` on PATH. If that command selects a different version, select Python 3.12 in this terminal before running setup.

## 5. Quick Start — One-Command Installation

For a new checkout, start on the integration branch. Skip cloning if you already have a working copy.

```powershell
git clone --branch dev https://github.com/khalilsleiman/techtalks-sitediary-ai.git
Set-Location techtalks-sitediary-ai
```

From the repository root, run the installer. It creates `backend/.venv`, installs the Python requirements and runs `npm ci` with the committed lockfile.

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
.\backend\.venv\Scripts\python.exe -m pip check
```

Next, configure both services (section 6), provision the databases (section 7) and start the application (section 8). All PowerShell examples below start at the repository root unless indicated.

## 6. Environment Configuration

Create local files only if missing. Compare existing files with the examples after pulling configuration changes. Keep local settings and credentials out of Git.

```powershell
if (!(Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }
if (!(Test-Path frontend/.env.local)) { Copy-Item frontend/.env.example frontend/.env.local }
```

### Backend Configuration

Edit `backend/.env`. Replace the placeholders with your own local credentials and a long random secret. The API and Alembic reject blank and sample session secrets. URL-encode special characters in the connection strings. Use a different secret for each environment.

```dotenv
DATABASE_URL=postgresql+psycopg://sitediary:DEV_PASSWORD@localhost:5432/sitediary
TEST_DATABASE_URL=postgresql+psycopg://sitediary_tests:TEST_PASSWORD@localhost:5432/sitediary_test
SESSION_SECRET=REPLACE_WITH_RANDOM_SECRET
FRONTEND_ORIGIN=http://localhost:3000
COOKIE_SECURE=false
R2_ACCOUNT_ID=
R2_ACCESS_KEY_ID=
R2_SECRET_ACCESS_KEY=
R2_BUCKET_NAME=
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4.1-mini
```

`FRONTEND_ORIGIN` must match the browser origin exactly. Use `COOKIE_SECURE=false` only for local HTTP. Restart FastAPI after editing these settings. Leave the OpenAI key empty for manual review and approval.

### Frontend Configuration

Set the API origin in `frontend/.env.local` before starting or building Next.js.

```dotenv
NEXT_PUBLIC_API_URL=http://localhost:8000
```

Use `localhost` for both services. The API client includes cookies on requests. Treat every `NEXT_PUBLIC_` value as public. Never place backend secrets in the frontend.

### Inspection photographs (SDA-11)

New defects require at least one photograph. Configure the four backend R2 variables for a private nonproduction bucket before registering through the live API. Scope object read/write credentials to that bucket, disable public access and keep evidence out of expiration rules. Tests use an in-memory bucket.

See the [SDA-11 guide](docs/SDA-11.md) for private Cloudflare R2 configuration, multipart requests, previews, conflict recovery, evidence retention and tests.

### Engineer approval (SDA-12)

In an active project, expand a Draft defect and select **Review for approval**. Review its site area and original photographs, confirm the final description, optionally enter a category, and select **Approve defect**. A legacy draft without original evidence can be completed through **Edit Draft**. Manual approval works without an OpenAI key.

`POST /defects/{defect_id}/approval` requires an authenticated project engineer, CSRF token, UUID `Idempotency-Key`, positive `expected_version` and nonblank `description`. A successful approval saves the confirmed text, changes Draft to Approved, and records the engineer and timestamp in the same transaction. The initial contractor assignment transition starts from Approved. If the review is stale, reload the latest defect before confirming again.

### Optional AI observations (SDA-13)

See the [SDA-13 guide](docs/SDA-13.md) for photo privacy, API examples, engineer review, retries, manual fallback and tests.

Apply the database migrations from `backend` with `.\.venv\Scripts\python.exe -m alembic upgrade head`. To enable generation, set `OPENAI_API_KEY` in the backend environment and restart the API. `OPENAI_MODEL` defaults to `gpt-4.1-mini` and can be set to a vision model supporting JSON output. Leave the key empty for manual operation.

Sign in as a project engineer, expand a saved Draft with original JPEG or PNG evidence, and open **AI observations (optional)**. Select an original photograph and choose **Generate observations**. The backend sends the selected metadata-stripped photograph and saved defect description to OpenAI. The form displays observations, an optional category, and editable proposed wording. **Accept and save draft text** applies only the reviewed description. **Discard suggestion** preserves the existing description. Approval remains a separate action.

The project-scoped defect API exposes `POST /projects/{project_id}/defects/{defect_id}/suggestions` with `photo_id`, `expected_version`, CSRF and `X-Request-ID`. Reuse the request ID for a network retry. Review through `PATCH .../suggestions/{suggestion_id}` with CSRF and either `{"decision":"rejected"}` or `{"decision":"accepted","description":"Reviewed wording"}`. Requests to OpenAI use a 20-second SDK timeout with automatic retries disabled. Missing configuration, unreadable evidence or provider failures leave the draft available for manual editing.

## 7. Database Configuration

### Database Environment Separation

Use a local development database named `sitediary` and a dedicated disposable PostgreSQL database named **`sitediary_test`**. Check the host and port as well as the database name. Never run tests against shared, development or production data.

Connect to your local instance as an administrator, for example with `psql -h localhost -U postgres -d postgres`. In psql, create any missing roles and databases once. The password prompts keep credentials out of SQL history. Match the two URLs in `backend/.env` to these settings.

```sql
CREATE ROLE sitediary LOGIN;
\password sitediary
CREATE DATABASE sitediary OWNER sitediary;
CREATE ROLE sitediary_tests LOGIN;
\password sitediary_tests
CREATE DATABASE sitediary_test OWNER sitediary_tests;
```

Exit psql with `\q`. Run migrations from `backend` so Alembic finds its configuration and local environment.

### Development migrations

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
```

### Test migrations and safety checks

In a fresh PowerShell window use the test commands below. Set `TEST_DATABASE_URL` in `backend/.env` or the shell. Alembic selects it only when `-x env=test` appears **before** the command. Application settings still require `DATABASE_URL` and `SESSION_SECRET`. In CI, set both database URLs to the isolated test database and supply a test-only secret.

```powershell
Set-Location backend
$py = '.\.venv\Scripts\python.exe'
& $py -m alembic -x env=test heads
& $py -m alembic -x env=test history
& $py -m alembic -x env=test upgrade head
& $py -m alembic -x env=test current
& $py -m alembic -x env=test check
```

Online test migrations and pytest check the PostgreSQL URL and verify `current_database()` equals `sitediary_test`. The test fixture uses savepoints and rolls back the outer test transaction. Keep the database disposable even with these checks.

### Migration management

The single head is `9b1e2c3d4f50` (repair notes), following `f13c28d93e92` (repair evidence), `eba50d31ac42` (rejection reasons) and `6b0dd11b43c4` (audit and RBAC merge). The latter joins `a9f24a054cc8` (history to repair) with `900aa94a02f8`, itself joining `d914ec327a50` (membership audit) and `f4c2a9d17b30` (contractor assignment). Both follow `af13c4db81e2` (AI suggestions), `e31c0a92b647` (approval category) and `ccf26b4df121` (inspection photographs). For a schema change, inspect the current heads, register models in `backend/migrations/env.py` and review the generated revision and its parent. Test a fresh upgrade and the existing upgrade path. Coordinate competing heads before integration. Never edit applied shared revisions or stamp over missing tables.

## 8. Running the Application

### Terminal 1 — Start the Backend

For the full local workflow, create both synthetic accounts on first use. Verify that `DATABASE_URL` points to a local development instance. The helper checks the database name `sitediary` and prompts for a password of at least 12 characters. It leaves existing accounts unchanged. Never run this helper on hosted data.

```powershell
Set-Location backend
.\.venv\Scripts\python.exe create_test_user.py
.\.venv\Scripts\python.exe create_test_user.py --contractor
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Check [API health](http://localhost:8000/health) and [interactive API documentation](http://localhost:8000/docs).

### Terminal 2 — Start the Frontend

```powershell
Set-Location frontend
npm run dev
```

Open [Sign in](http://localhost:3000/login) as `engineer@example.com` with the password you chose. Create a project, add a site area and register a draft using synthetic images. Refresh and verify the saved description and previews.

In **View members**, add `contractor@example.com` as a contractor. The helper grants no project access. Approve and assign the defect. In another browser profile, sign in as the contractor and use **My assignments** to submit repair photos. Refresh the engineer's project, reject with a reason, resubmit as the contractor and verify the new attempt as the engineer. Check the history and PDF. Leave the AI key empty to exercise manual operation. A normal local server needs private R2 storage for photographs. The in-memory test fixture is confined to verification.

## 9. Testing and Quality Assurance

### Backend tests and quality checks

First apply the test migrations in section 7. Use a fresh shell with the local test settings. No live R2 credentials are needed.

```powershell
Set-Location backend
$py = '.\.venv\Scripts\python.exe'
& $py -m pytest -q
& $py -m ruff check .
& $py -m ruff format --check .
```

For focused authentication coverage, run `& $py -m pytest -q tests/test_auth.py tests/test_auth_permissions.py tests/test_write_auth.py` in the same terminal. Run the complete suite before review. Check formatting on changed files and report any existing repository-wide failures separately.

### Frontend quality checks

Stop the dev server before a clean install or production build. Use the local API URL from section 6.

```powershell
Set-Location frontend
npm ci
npm run lint
npx next typegen
npx tsc --noEmit
npm run build
npm audit
npm audit --omit=dev
```

Compare the complete audit with the production dependency audit. Review the dependency paths and proposed upgrades before changing the lockfile. Avoid forced upgrades.

### Browser testing

After building, run `npm run start` from `frontend`. In a separate terminal, follow the [SDA-11 browser setup](docs/SDA-11.md#verification) to install Playwright Core outside the checkout and run `node --test --test-concurrency=1 tests/browser/sda-9-members.cjs tests/browser/sda-11-reload.cjs tests/browser/sda-12-approval.cjs tests/browser/sda-13-suggestions.cjs tests/browser/sda-14-assignment.cjs tests/browser/sda-15-dashboard.cjs tests/browser/sda-16-repair-submission.cjs tests/browser/sda-17-repair-review.cjs`. These regressions intercept API requests.

For a full check with the local backend and isolated storage, sign in, refresh, create a project and area, save a draft with photographs, check private previews, edit and refresh again. Sign out and confirm a protected URL requires login.

### Continuous integration

Both workflows run on pull requests including those targeting `dev`, and on pushes to `dev` or `main`. [Backend CI](.github/workflows/backend-ci.yml) runs Ruff lint, checks formatting of changed Python files on PRs, requires one Alembic head, upgrades isolated PostgreSQL 17, checks schema consistency and runs pytest on Python 3.12. [Frontend CI](.github/workflows/frontend-ci.yml) uses Node 24, a clean npm install, ESLint, TypeScript, a production build and existing browser regressions in Chrome with intercepted API requests. Neither workflow deploys.

## 10. Git and GitHub Collaboration

### Branching strategy

**Feature branch → `dev` → `main`**. Use `dev` for integration and `main` for releases. Keep shared history intact. Start with a clean working tree and choose a descriptive branch name for the Jira task.

```powershell
git status
git fetch origin
git switch dev
git pull --ff-only origin dev
git switch -c feature/example-task
```

Review the diff, stage only the intended files, inspect `git diff --cached` and run `git diff --cached --check`. Use a conventional commit such as `fix(auth): reject expired sessions` and push the feature branch with `git push -u origin HEAD`.

### Stacked pull requests

If work depends on an unmerged feature, branch from that feature and target it in the dependent PR. Record the parent PR, the intended integration order and any shared migrations. **Merging a child into its parent updates only that feature branch.** Check that the parent carries the child changes into `dev`. If the parent merged earlier, the remaining changes still need a reviewed path into `dev`.

To check whether a particular commit reached `dev` with its history intact, run the following with the actual commit ID.

```powershell
git fetch origin
$commit = Read-Host 'Commit SHA to check'
git merge-base --is-ancestor $commit origin/dev
$LASTEXITCODE
```

Exit 0 confirms ancestry. Exit 1 means that commit is absent from the history. For squash or rebase merges, inspect the integrated diff and test the resulting behavior. Resolve other errors before drawing conclusions.

### Review and integration

For a normal feature PR, target `dev`. On the feature branch, run `git fetch origin` and `git merge origin/dev` before final review. For a stacked PR, synchronize with its actual base. Resolve conflicts with the other contributors, rerun affected tests and push normally. Do not force-push shared branches.

Include the following in the pull request.

- The related Jira issue.
- A description of the implemented feature.
- Relevant technical decisions.
- Relevant tests and their results.
- Screenshots for user-interface changes.
- Database migration details, if applicable.
- Known limitations or integration considerations.

Request review from at least one other team member before merging.

Address review comments, resolve dependencies and check CI before merging. Confirm integration into `dev` before cleaning up a feature branch.

## 11. Adding New Dependencies

### Backend

Add required libraries to `backend/requirements.txt`, or development-only libraries to `backend/requirements-dev.txt`.

Install and test the updated dependencies locally before committing the manifest.

### Frontend

Run `npm install <package-name>` from `frontend` for a runtime dependency or `npm install -D <package-name>` for development tools. Substitute the actual package name. Commit both `package.json` and `package-lock.json` when they change.

### Synchronizing Dependencies

After pulling dependency changes, rerun setup.

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Run the command from the repository root.

This keeps local environments consistent with the repository.

Do not commit `node_modules`, `.venv`, or other generated dependency directories.

---

## 12. Feature Completion Requirements

Use this checklist before requesting review.

- Meets the approved PRD and TDD requirements.
- Satisfies the associated Jira acceptance criteria.
- Includes the necessary frontend, backend, and database changes.
- Validates inputs and handles errors appropriately.
- Enforces authentication and authorization where required.
- Protects private photographs and sensitive information.
- Maintains correct defect status transitions and audit history.
- Includes relevant automated tests.
- Passes applicable build and quality checks.
- Includes required database migrations.
- Is documented and submitted through a pull request.

A feature is considered complete only after review, successful integration into `dev`, and acceptance by the team.

### Jira Workflow

The team uses Jira to manage development tasks, sprint planning, feature ownership, and progress tracking.

Move issues through the standard workflow.

```text
To Do → In Progress → In Review → Done
```

Developers must keep their assigned issues updated.

Move an issue to `In Review` when the implementation is ready and the corresponding pull request is available for review.

Move an issue to `Done` only after the implementation has been accepted and successfully integrated.

Report blockers and dependencies as early as possible.

---

## 13. Security and Privacy

### Authentication and CSRF convention

| Operation | Required behavior |
|---|---|
| `GET /health` and `POST /auth/login` | Public. Login verifies credentials and account status, applies rate limits and sets a session cookie. |
| Protected reads | Use `Depends(get_current_user)`. Send the session cookie. GET requests need no CSRF header. |
| Project and site area creation, defect registration and draft edits | Use `Depends(get_current_user_for_write)`. Send the cookie, `X-CSRF-Token` and a UUID `X-Request-ID`. Use a new ID per operation and reuse it only for an identical retry. |
| Membership changes | Project engineers use `get_current_user_for_write` and a UUID `X-Request-ID`. Include `expected_version` for changes to an active membership. |
| Engineer approval | Use `get_current_user_for_write` with a UUID `Idempotency-Key`. |
| Assignment, repair submission and review | Use `get_current_user_for_write`, a UUID `Idempotency-Key` and the current defect version. |
| AI generation and review | Both use `get_current_user_for_write`. Generation also requires a UUID `X-Request-ID`. |
| `POST /auth/logout` | Uses `require_csrf` and revokes the active session, clears the cookie and returns 204. |

Login and `GET /auth/me` return the CSRF token in the **`X-CSRF-Token` response header**. Keep it in memory, recover it on reload and send it with authenticated writes. Include browser credentials on cross-origin API calls. The `sitediary_session` cookie is HttpOnly and SameSite=Lax. Sessions expire after eight hours or 30 minutes of inactivity.

### Authorization and transaction safety

The write dependency shares a validated session between CSRF and user checks for that request. Missing, expired or revoked sessions and inactive users yield 401. A missing or incorrect token on an active session yields 403 before session activity is refreshed or an upload is parsed.

Successful authentication commits session activity before business logic. A later permission or validation failure can still leave that activity update in place. Keep pending business writes out of authentication dependencies. Apply project and role checks in the service layer and commit the domain changes, audit events and request receipt together where applicable.

Creating a project requires `can_create_projects`. Site area and draft writes require active engineer membership on an active project. Enforce these checks server-side, scope queries to the project and verify evidence access before serving bytes. Contractors can read their current assignments and associated private evidence. Engineers must hand over all unresolved assignments before changing or removing a contractor's role. See the [project permission matrix](docs/SDA-9.md#permission-matrix).

### API errors

The integrated API uses FastAPI's `detail` field, including validation error lists. TDD section 5.2 describes a `success` flag and an `error` object with `code` and `message`. Keep existing clients and tests compatible until the team agrees on a coordinated API change.

### Session Security

Do not store session tokens in browser local storage or expose them to frontend JavaScript.

Production cookies must use secure HTTPS configuration.

Sensitive authentication information must not be written to application logs.

### AI and Data Privacy

AI assistance must remain optional and must never automatically approve or verify construction repairs.

Engineers retain responsibility for reviewing AI-generated suggestions and making final decisions.

Use synthetic project data and photographs during development unless appropriate authorization and privacy safeguards are established.

Never upload confidential construction information or personal data to external services without authorization.

---

## 14. Common Problems and Solutions

| Symptom | Check |
|---|---|
| Wrong Python or missing packages | Check `python --version`, rerun setup with Python 3.12 and invoke the virtual environment executable directly. |
| Database connection fails | Verify the local service, port, roles, URL encoding and working directory. Shell variables override file settings. |
| Test database rejected or tables missing | Check `TEST_DATABASE_URL` and the actual server. Apply the test migrations from section 7. Keep all safety checks enabled. |
| More than one Alembic head | Inspect history and coordinate migration parents before integration. |
| Browser cannot reach the API | Check `/health`, `FRONTEND_ORIGIN` and `NEXT_PUBLIC_API_URL`. Restart both servers and rebuild after public variable changes. |
| Login disappears on refresh | Use matching hostnames, credentials on fetch and local HTTP cookie settings. Sign in again if expired. |
| Write returns 403 or 422 | Recover the token from `/auth/me`, verify roles and supply the required UUID and fields. Registration needs multipart photographs. |
| Edit returns 409 | Preserve unsaved text, use **Reload Latest Draft** and reconcile the version and changes before saving. |
| Upload returns 503 | Check private bucket settings and backend credentials in the [photo guide](docs/SDA-11.md). |
| Frontend dependency mismatch | Stop Next.js and run `npm ci` from `frontend` using the committed lockfile. |

## 15. Deployment

**Temporary staging without a custom domain.** On Vercel set `NEXT_PUBLIC_API_URL=/api` and `RENDER_API_URL` to the Render HTTPS origin. On Render set `FRONTEND_ORIGIN` to the exact Vercel staging origin and `COOKIE_SECURE=true`. Follow the [rewrite setup and hosted checks](docs/SDA-21.md#temporary-staging-without-a-custom-domain). Local development keeps the direct URL in section 6.

Phase 2 integrated SDA-20 and verified the complete API lifecycle locally with AI disabled and an in-memory storage bucket. See the [SDA-21 readiness report and deployment sequence](docs/SDA-21.md) for results, missing settings, CI coverage, limitations and staging checks. Hosted deployment and live R2 verification remain open.

For a direct browser connection in production, follow these steps.

1. Use two HTTPS subdomains under the same controlled domain for Vercel and Render. Separate provider domains can prevent the current [SameSite=Lax session cookie](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie) from accompanying browser requests. Keep `COOKIE_SECURE=true`, one exact `FRONTEND_ORIGIN`, credentialed CORS and CSRF checks.
2. Configure Render PostgreSQL and private R2 on the backend only. From `backend`, install runtime requirements, run Alembic once per release and verify the current head. Start Uvicorn on `0.0.0.0` and the assigned port. Verify the trusted proxy chain before relying on client IP limits. Never trust arbitrary forwarding headers.
3. Build Vercel from `frontend` with the canonical API origin in `NEXT_PUBLIC_API_URL`. Rebuild after changes. Before release, repeat the two-role workflow, verify restricted access and test storage, backups, throttling and PDF downloads. The health endpoint checks process liveness only.

## 16. Project Documentation

- [SDA-9 — Project members and access control](docs/SDA-9.md) covers roles, the permission matrix, audit events, assignment checks and screenshots.
- [SDA-10 — Defect registration](docs/SDA-10.md) covers the engineer workflow, API, migrations, screenshots and tests.
- [SDA-11 — Inspection photographs](docs/SDA-11.md) covers evidence handling, private storage, screenshots and conflict recovery.
- [SDA-12 — Engineer approval](docs/SDA-12.md) covers evidence review, approval requests, audit history and conflict recovery.
- [SDA-13 — Optional AI observations](docs/SDA-13.md) covers suggestion review, privacy and manual fallback.
- [SDA-14 — Contractor assignment](docs/SDA-14.md) covers permissions, handovers, UTC dates and assignment history.
- [SDA-15 Contractor dashboard](docs/SDA-15.md) covers assignment filters, inspection evidence, access changes and history.
- [SDA-16 Repair submissions](docs/SDA-16.md) covers contractor uploads, retries and engineer access to prior attempts.
- [SDA-17 Engineer repair review](docs/SDA-17.md) covers verification, rejection, resubmission and closure.
- [SDA-18 Defect history](docs/SDA-18.md) covers visibility, sequencing and repair integration.
- [SDA-19 Individual reports](docs/SDA-19.md) includes a [synthetic sample PDF](docs/samples/SDA-19-sample-report.pdf).
- [SDA-20 Lifecycle tests](docs/SDA-20.md) cover the full API workflow, contractor permission denials and seeded history scenarios. Run `python -m pytest -v tests/test_e2e_lifecycle.py` from `backend` using the isolated test database in section 9.
- [SDA-21 Integration and deployment](docs/SDA-21.md) records local readiness and remaining release steps.
- [Feature ownership](docs/FEATURE_OWNERSHIP.md) records responsibilities agreed at sprint planning.
- The Product Requirements Document (PRD) and Technical Design Document (TDD) in Notion define scope, acceptance criteria, architecture, interfaces and security decisions. Record major changes there before integration.
- Jira tracks sprint work and dependencies. Sprint reports summarize progress, blockers and priorities.

## 17. Team Communication

Keep Jira updated, flag blockers early and coordinate changes to shared routes, migrations and security controls. Review teammates' pull requests and record decisions that affect integration.

**Team Leader** — Hadi Faraj

**Repository** — https://github.com/khalilsleiman/techtalks-sitediary-ai

---

**SiteDiary AI — TechTalks Python Development Internship, November 2026**

*Built collaboratively by Khalil Sleiman, Hadi Faraj, Asaad Nassar, and Karim Kanaan.*
