
# SiteDiary AI — Defect Inspection & Reporting

**TechTalks | November 2026 | Python Development Internship**

SiteDiary AI is a web-based construction defect inspection and reporting system designed to help engineers and contractors manage defects efficiently.

The application enables authorized engineers to register construction defects, upload photographs, assign contractors, review repair evidence, track defect status, and generate PDF reports. Optional AI assistance provides draft observations and descriptions, while engineers retain full control over final decisions.

The complete defect-management workflow is designed to remain functional without AI.

---

## 1. Project Team

| Name | Role |
|---|---|
| Khalil Sleiman | Team Leader & Developer |
| Hadi Faraj | Developer |
| Asaad Nassar | Developer |
| Karim Kanaan | Developer |

### Development Approach

The team follows **feature-based development**.

Each developer is responsible for implementing assigned features end to end, including:

- Frontend interfaces
- Backend APIs and business logic
- Database integration
- Testing and validation
- Feature documentation

All developers collaborate on shared components, integration, code reviews, and troubleshooting.

Feature ownership and responsibilities are documented in `docs/FEATURE_OWNERSHIP.md`.

---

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
| AI integration | OpenAI API — GPT-4.1 mini |
| PDF generation | ReportLab |
| Backend testing | pytest, HTTPX |
| Backend code quality | Ruff |
| Frontend code quality | ESLint, TypeScript |
| Frontend testing | Playwright (planned) |
| CI/CD | GitHub Actions |
| Frontend hosting | Vercel |
| Backend hosting | Render |
| Database hosting | Render PostgreSQL |
| Project management | Jira |
| Technical documentation | Notion |

### Current Implementation Status

**Last updated: December 3, 2026**

The following features have been implemented and integrated into the `dev` branch:

- User authentication and session management.
- Login and logout functionality.
- CSRF protection.
- Project creation and management.
- Site area creation and management.
- Project-based membership and permission checks.
- Request idempotency for project and site area creation.
- Database models and Alembic migrations.
- Authentication and project management frontend interfaces.
- Backend automated tests and continuous integration.

The remaining defect lifecycle features, contractor repair workflows, audit history, PDF reporting, end-to-end testing, and deployment are under development.

AI assistance remains optional.

The application is not yet production-ready.

---

## 3. Repository Structure

```text
techtalks-sitediary-ai/
├── .github/
│   └── workflows/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── main.py
│   ├── migrations/
│   │   └── versions/
│   ├── tests/
│   ├── alembic.ini
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   └── .env.example
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── contexts/
│   │   └── lib/
│   ├── package.json
│   ├── package-lock.json
│   └── .env.example
│
├── docs/
│   └── FEATURE_OWNERSHIP.md
│
├── setup.ps1
├── .gitignore
└── README.md
```

### Folder Responsibilities

| Folder | Purpose |
|---|---|
| `backend/app/api` | API routes and endpoints |
| `backend/app/core` | Application configuration, authentication, permissions, and shared security utilities |
| `backend/app/models` | SQLAlchemy database models |
| `backend/app/schemas` | Request and response validation |
| `backend/app/services` | Business logic and external integrations |
| `backend/migrations` | Database migration configuration and migration history |
| `backend/tests` | Backend automated tests |
| `frontend/src/app` | Next.js pages, layouts, and application routes |
| `frontend/src/components` | Reusable frontend components |
| `frontend/src/contexts` | Shared frontend application state |
| `frontend/src/lib` | API clients, types, and frontend utilities |
| `frontend/public` | Public static assets |
| `docs` | Technical documentation and team coordination |
| `.github/workflows` | Automated GitHub Actions workflows |

The folder structure may evolve as features are implemented.

---

## 4. Prerequisites

Before setting up the project, each team member must install the following tools:

| Tool | Requirement |
|---|---|
| Git | Installed and configured |
| Python | Version 3.12 |
| Node.js | Version 22 LTS or another compatible version |
| npm | Installed with Node.js |
| VS Code | Recommended |
| PostgreSQL | Version 17, required for backend development and testing |
| pgAdmin | Optional PostgreSQL administration interface |

### Verify Installed Tools

Open PowerShell or the VS Code terminal:

```powershell
git --version
python --version
node --version
npm --version
```

Ensure all commands execute successfully.

Verify that PostgreSQL is installed and its database service is running.

**Note:** The automated setup installs project libraries, not system-level tools such as Python, Node.js, Git, or PostgreSQL.

---

## 5. Quick Start — One-Command Installation

The team leader has prepared an automated setup script to simplify environment configuration.

Every developer follows the same process.

### Step 1 — Clone the Repository

Open PowerShell or the VS Code terminal:

```powershell
git clone https://github.com/khalilsleiman/techtalks-sitediary-ai.git
cd techtalks-sitediary-ai
```

Ensure you have the necessary repository access and permissions.

Switch to the development integration branch:

```powershell
git switch dev
git pull --ff-only origin dev
```

### Step 2 — Install All Project Dependencies

Run the following command from the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

The setup script automatically:

1. Creates a Python virtual environment in `backend/.venv`.
2. Installs the backend Python dependencies.
3. Installs backend development and testing libraries.
4. Installs the frontend dependencies using npm.
5. Uses the committed frontend lockfile to ensure consistent package versions.

When successful, the terminal displays:

```text
SiteDiary AI dependencies installed successfully!
```

**Important:** Do not install individual Python or npm libraries manually unless a new dependency is required for an approved feature.

When adding a dependency, update the relevant dependency manifest and commit the changes so the entire team can reproduce the environment.

The setup script currently supports **Windows PowerShell**.

Dependency installation does not automatically create PostgreSQL databases or configure application secrets. Complete Sections 6 and 8 before running database-backed features.

---

## 6. Environment Configuration

Application secrets and local settings must not be committed to GitHub.

The repository provides example environment files.

### Backend Configuration

From the repository root:

```powershell
if (-not (Test-Path .\backend\.env)) {
    Copy-Item .\backend\.env.example .\backend\.env
}
```

### Frontend Configuration

```powershell
if (-not (Test-Path .\frontend\.env.local)) {
    Copy-Item .\frontend\.env.example .\frontend\.env.local
}
```

These commands avoid overwriting existing local configuration files.

Edit the generated files to match your local development environment.

### Environment Variables

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Local development PostgreSQL connection URL |
| `TEST_DATABASE_URL` | Dedicated PostgreSQL test database connection URL. Must target `sitediary_test`, never the development or production database |
| `SESSION_SECRET` | Secret used for session-related security |
| `FRONTEND_ORIGIN` | Allowed frontend origin, e.g., http://localhost:3000 |
| `COOKIE_SECURE` | `false` for local HTTP development and `true` for HTTPS production |
| `OPENAI_API_KEY` | Backend-only OpenAI API credential |
| `OPENAI_MODEL` | Selected AI model |
| `R2_*` | Cloudflare R2 storage configuration |
| `NEXT_PUBLIC_API_URL` | Frontend API base URL, e.g., http://localhost:8000 |

### Backend Environment Example

The following values are examples for local development:

```dotenv
DATABASE_URL=postgresql+psycopg://sitediary:change-me@localhost:5432/sitediary
TEST_DATABASE_URL=postgresql+psycopg://sitediary:change-me@localhost:5432/sitediary_test

SESSION_SECRET=replace-with-a-strong-random-secret
FRONTEND_ORIGIN=http://localhost:3000
COOKIE_SECURE=false

R2_ACCOUNT_ID=
R2_ACCESS_KEY_ID=
R2_SECRET_ACCESS_KEY=
R2_BUCKET_NAME=

OPENAI_API_KEY=
OPENAI_MODEL=gpt-4.1-mini
```

Replace placeholder credentials with your actual local configuration.

A random session secret can be generated using the backend Python environment:

```powershell
.\backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

Store the generated value in `backend/.env`.

### Frontend Environment Example

The `frontend/.env.local` file should contain:

```dotenv
NEXT_PUBLIC_API_URL=http://localhost:8000
```

Restart the frontend development server after changing environment variables.

Only configure external service credentials when the relevant integration is implemented and approved for use.

Never commit `.env`, `.env.local`, API keys, database passwords, session secrets, or other sensitive credentials.

### Inspection photographs (SDA-11)

New drafts require at least one inspection photograph. Engineers can append photographs when editing a draft. Each save accepts up to five still JPEG or PNG files, with limits of 10 MiB and 24 megapixels per file.

See the [SDA-11 guide](docs/SDA-11.md) for private Cloudflare R2 configuration, multipart requests, previews, conflict recovery, evidence retention and tests. Use its registration example on branches that include SDA-11.

---

## 7. Running the Application

After completing dependency installation, environment configuration, and development database migrations, start the backend and frontend in separate terminals.

See Section 8 for database setup.

### Terminal 1 — Start the Backend

From the repository root:

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

The backend runs at:

- API: http://localhost:8000
- Health check: http://localhost:8000/health
- Swagger documentation: http://localhost:8000/docs

Expected health-check response:

```json
{
  "status": "ok"
}
```

A successful health check does not independently confirm PostgreSQL connectivity.

### Terminal 2 — Start the Frontend

Open a new terminal from the repository root:

```powershell
cd frontend
npm run dev
```

Open:

http://localhost:3000

The frontend and backend currently run as separate development servers.

An active user account is required to sign in. Project creation additionally requires the appropriate account-level permission.

**Note:** Starting both servers is separate from the one-command dependency installation. The complete defect lifecycle is not yet fully integrated.

---

## 8. Database Configuration

SiteDiary AI uses PostgreSQL 17 with SQLAlchemy and Alembic.

### Database Environment Separation

The project uses separate databases for development and automated testing.

| Environment | Database | Configuration |
|---|---|---|
| Development | `sitediary` | `DATABASE_URL` |
| Testing | `sitediary_test` | `TEST_DATABASE_URL` |
| Production | Dedicated production database | Deployment environment configuration |

Development and test databases must remain separate.

Never run automated tests against development, shared project data, or production databases.

### Step 1 — Create a PostgreSQL Role

Using pgAdmin or `psql`, connect to the local PostgreSQL server as an administrator.

Create a local application role:

```sql
CREATE USER sitediary
WITH PASSWORD 'replace-with-a-strong-local-password';
```

If the role already exists, reuse it after verifying its credentials and permissions.

### Step 2 — Create the Development Database

```sql
CREATE DATABASE sitediary OWNER sitediary;
```

### Step 3 — Create the Test Database

```sql
CREATE DATABASE sitediary_test OWNER sitediary;
```

Execute database creation statements individually, outside an explicit transaction.

If either database already exists, verify its ownership and configuration instead of recreating or deleting it.

### Step 4 — Configure Database Connections

Open `backend/.env` and configure both connection URLs:

```dotenv
DATABASE_URL=postgresql+psycopg://sitediary:change-me@localhost:5432/sitediary

TEST_DATABASE_URL=postgresql+psycopg://sitediary:change-me@localhost:5432/sitediary_test
```

Replace `change-me` with your actual PostgreSQL password.

Special characters in database passwords must be URL-encoded when included in connection URLs.

Examples:

| Character | URL-encoded value |
|---|---|
| `@` | `%40` |
| `#` | `%23` |
| `%` | `%25` |
| `:` | `%3A` |
| `/` | `%2F` |

Do not commit or share actual database credentials.

### Step 5 — Apply Development Database Migrations

From the repository root:

```powershell
cd backend
```

Verify that `DATABASE_URL` points to the intended local development database before running migrations. Also check for existing terminal environment variables that could override `.env` settings.

Apply all available migrations:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Verify the current development migration revision:

```powershell
.\.venv\Scripts\python.exe -m alembic current
```

### Step 6 — Apply Test Database Migrations

The Alembic configuration supports an explicit test environment.

Run:

```powershell
.\.venv\Scripts\python.exe -m alembic -x env=test upgrade head
```

Verify the current test database migration revision:

```powershell
.\.venv\Scripts\python.exe -m alembic -x env=test current
```

The `-x env=test` argument instructs Alembic to use `TEST_DATABASE_URL` instead of the development database connection.

### Test Database Safety Checks

The backend test configuration and Alembic test environment enforce the following requirements:

- `TEST_DATABASE_URL` must be configured.
- The database must use PostgreSQL.
- The database name must be exactly `sitediary_test`.
- The actual connected database is verified before test execution or online test migrations.
- Invalid or unsafe test database configurations are rejected.

Do not remove or bypass these safety checks.

Use a dedicated local test database containing no real project or production data.

### Migration Management

After pulling changes that contain new migrations, update both local databases:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic -x env=test upgrade head
```

Run these commands from the `backend` directory after verifying the configured database targets.

To inspect available migration heads:

```powershell
.\.venv\Scripts\python.exe -m alembic heads
```

To check whether database model changes require additional migrations:

```powershell
.\.venv\Scripts\python.exe -m alembic check
```

For the test database:

```powershell
.\.venv\Scripts\python.exe -m alembic -x env=test check
```

Developers must coordinate migration changes when working on related database models.

Do not modify previously integrated migration files or resolve migration conflicts without coordinating with the team.

Never run destructive database operations against shared or production databases without explicit authorization, appropriate backups, and a reviewed recovery plan.

---

## 9. Testing and Quality Assurance

All features must be tested before being merged into the `dev` branch.

### Backend Tests

Before running backend tests, ensure that:

1. PostgreSQL is running.
2. The dedicated `sitediary_test` database exists.
3. `TEST_DATABASE_URL` is configured in `backend/.env`.
4. All required migrations have been applied to the test database.
5. Backend development dependencies are installed.

From the repository root:

```powershell
cd backend
```

Run the complete backend test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

For detailed test results:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

To run a specific test file:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_projects.py -v
```

### Backend Code Quality

Run Ruff linting:

```powershell
.\.venv\Scripts\python.exe -m ruff check .
```

Check code formatting:

```powershell
.\.venv\Scripts\python.exe -m ruff format --check .
```

If formatting changes are required, format the relevant files and review the resulting Git diff.

Avoid unrelated formatting changes across the repository.

### Backend Testing Baseline

As of December 3, 2026, the authentication and project management regression suite contains 87 passing tests.

The existing test coverage includes:

- User authentication and session management.
- Login and logout behavior.
- CSRF protection.
- Project creation and listing.
- Site area creation and listing.
- Project membership and permission enforcement.
- Invalid request handling.
- Request idempotency.
- Project data isolation.
- Transaction rollback and concurrency scenarios.

The number of tests will increase as additional features are integrated.

An existing Starlette TestClient deprecation warning remains under review. Dependency changes must be coordinated and tested before adoption.

### Frontend Quality Checks

From the repository root:

```powershell
cd frontend
```

Run ESLint:

```powershell
npx eslint .
```

Run TypeScript validation:

```powershell
npx tsc --noEmit
```

### Frontend Production Build

```powershell
npm run build
```

The production build must complete successfully before frontend changes are considered ready for integration.

### Frontend Dependency Security Audit

```powershell
npm audit
```

Production-only dependency audit:

```powershell
npm audit --omit=dev
```

At initial setup, the production dependency audit reported zero vulnerabilities, while development-tool dependencies had outstanding high-severity advisories.

These historical results do not replace a current security audit.

Do not run `npm audit fix --force` without reviewing the resulting dependency changes and verifying compatibility.

### Browser Testing

Playwright is planned for end-to-end testing.

End-to-end tests will validate the complete defect lifecycle, including:

- Engineer authentication.
- Defect registration.
- Engineer approval.
- Contractor assignment.
- Repair evidence submission.
- Repair rejection and resubmission.
- Final verification and closure.
- Audit history.
- Individual defect PDF reporting.

The configuration and browser dependencies must be verified before browser tests become part of the required workflow.

### Continuous Integration

GitHub Actions currently runs backend CI checks.

Developers must review the workflow results associated with their pull requests before merging.

Additional frontend and end-to-end CI checks will be expanded as the project develops.

Passing CI does not replace code review or manual validation of relevant user workflows.

---

## 10. Git and GitHub Collaboration

The team uses GitHub for source control, feature development, code review, and integration.

### Branching Strategy

| Branch | Purpose |
|---|---|
| `main` | Stable, reviewed releases |
| `dev` | Shared development and feature integration |
| `feature/*` | Individual feature implementation |
| `fix/*` | Bug fixes and targeted improvements |

The standard integration workflow is:

```text
Feature Branch
      |
      v
Pull Request
      |
      v
Code Review + CI
      |
      v
     dev
      |
      v
Integration and Release Verification
      |
      v
     main
```

Feature branches must be created from `dev` and merged back into `dev` through reviewed pull requests.

Changes are promoted from `dev` to `main` only after integration and release verification.

Developers should not push feature changes directly to either shared branch.

### Step 1 — Update Your Local Development Branch

Before starting a new feature, ensure your current working changes are safely committed or otherwise preserved.

```powershell
git switch dev
git pull --ff-only origin dev
```

### Step 2 — Create a Feature Branch

Example:

```powershell
git switch -c feature/defect-registration
```

### Step 3 — Implement and Test the Feature

Develop the required frontend, backend, database, and testing changes according to the approved PRD and TDD.

Coordinate with teammates when changing shared models, API contracts, authentication dependencies, or database migrations.

### Step 4 — Review and Commit Changes

Inspect the current changes:

```powershell
git status
git diff
```

Stage only the intended files.

Example:

```powershell
git add backend/app/api/defects.py
```

Review staged changes:

```powershell
git diff --cached
```

Create a descriptive commit:

```powershell
git commit -m "feat: implement defect registration"
```

Before committing, verify that no credentials, generated environments, or unnecessary files are included.

### Step 5 — Push the Feature Branch

```powershell
git push -u origin feature/defect-registration
```

### Step 6 — Create a Pull Request

Open GitHub and create a pull request with:

```text
Base branch: dev
Compare branch: feature/defect-registration
```

The pull request should include:

- The related Jira issue.
- A description of the implemented feature.
- Relevant technical decisions.
- Relevant tests and their results.
- Screenshots for user-interface changes.
- Database migration details, if applicable.
- Known limitations or integration considerations.

Request review from at least one other team member before merging.

### Step 7 — Synchronize Before Integration

Before merging a feature branch, synchronize it with the latest development branch.

From the feature branch:

```powershell
git fetch origin
git merge origin/dev
```

Resolve any conflicts carefully and rerun applicable tests.

Do not force-push or overwrite another developer's work.

### Step 8 — Review and Merge

A pull request is ready for integration when:

- The implementation meets its acceptance criteria.
- Applicable automated tests pass.
- CI checks pass.
- Relevant review comments are addressed.
- Integration dependencies are resolved.
- At least one teammate has reviewed the changes.

Merge approved feature pull requests into `dev`.

### Step 9 — Clean Up Merged Branches

After confirming that the feature has been fully integrated, update the local development branch:

```powershell
git switch dev
git fetch origin --prune
git pull --ff-only origin dev
```

Verify merged local branches:

```powershell
git branch --merged dev
```

Delete only feature branches confirmed as merged:

```powershell
git branch -d feature/defect-registration
```

Never delete `main` or `dev` during feature branch cleanup.

### Branch Naming Examples

```text
feature/project-access
feature/defect-registration
feature/contractor-workflow
feature/ai-assistance
feature/pdf-reporting
fix/defect-status
```

Branch names represent features, not permanent developer roles.

### Commit Message Examples

```text
feat: implement defect registration
fix: handle invalid session tokens
test: add project permission tests
docs: document test database configuration
refactor: centralize authenticated write dependencies
chore: update backend dependencies
```

---

## 11. Adding New Dependencies

All developers share the same project dependency configuration.

### Backend

Add required libraries to `backend/requirements.txt`, or development-only libraries to `backend/requirements-dev.txt`.

Install and test the updated dependencies locally before committing the manifest.

### Frontend

When a new frontend library is required, install it using npm:

```powershell
cd frontend
npm install package-name
```

For development-only dependencies:

```powershell
npm install -D package-name
```

Commit both `package.json` and `package-lock.json` when they change.

### Synchronizing Dependencies

After pulling dependency changes, teammates rerun:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Run the command from the repository root.

This keeps local environments consistent with the repository.

Do not commit `node_modules`, `.venv`, or other generated dependency directories.

---

## 12. Feature Completion Requirements

A feature is considered ready for review when it:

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

The standard task workflow is:

```text
To Do → In Progress → In Review → Done
```

Developers must keep their assigned issues updated.

Move an issue to `In Review` when the implementation is ready and the corresponding pull request is available for review.

Move an issue to `Done` only after the implementation has been accepted and successfully integrated.

Report blockers and dependencies as early as possible.

---

## 13. Security and Privacy

Security is a core requirement of SiteDiary AI.

The implementation must enforce:

- Project-based access control for engineers and contractors.
- Backend authorization for protected operations.
- Secure server-side sessions.
- Argon2id password hashing.
- CSRF protection.
- Login rate limiting.
- Private storage of defect photographs and repair evidence.
- Backend-only access to OpenAI and storage credentials.
- Validation of uploaded files.
- Accurate status history and audit records.
- Engineer review of all AI-generated suggestions.

### Authentication and CSRF Convention

Shared authentication dependencies are defined in:

```text
backend/app/core/dependencies.py
```

Developers must use the appropriate dependency when implementing protected API endpoints.

| Endpoint Type | Dependency |
|---|---|
| Authenticated read endpoints | `get_current_user` |
| Authenticated state-changing endpoints | `get_current_user_for_write` |
| Logout | Dedicated `require_csrf` dependency and session revocation |

### Authenticated Read Endpoints

Use `get_current_user` for authenticated read operations.

Example:

```python
from fastapi import Depends

from app.core.dependencies import get_current_user
from app.models.user import User


def protected_read(
    user: User = Depends(get_current_user),
):
    ...
```

### Authenticated Write Endpoints

Use `get_current_user_for_write` for authenticated state-changing operations.

Example:

```python
from fastapi import Depends

from app.core.dependencies import get_current_user_for_write
from app.models.user import User


def protected_write(
    user: User = Depends(get_current_user_for_write),
):
    ...
```

The combined dependency ensures that:

1. The session is validated.
2. The CSRF token is validated.
3. The authenticated user is retrieved.
4. Business logic executes only after successful authentication and CSRF validation.

Authenticated POST, PUT, PATCH, and DELETE endpoints must enforce CSRF protection.

The login endpoint establishes a new authenticated session and does not use the authenticated write dependency.

The logout endpoint retains its dedicated CSRF validation and server-side session revocation logic.

### Authorization Requirements

Authentication and CSRF protection do not replace authorization.

Developers must additionally verify:

- Active project membership.
- The user's role within the target project.
- Permission to perform the requested operation.
- Ownership or assignment restrictions where applicable.
- Relationships between projects, defects, repair submissions, and uploaded evidence.

Authorization must be enforced by the backend, not only by hiding frontend controls.

### Transaction Safety

Authentication dependencies must execute before business operations begin.

Avoid introducing unrelated database commits inside active business transactions.

Operations involving multiple related database changes must preserve transaction integrity and roll back appropriately when failures occur.

### Session Security

Session tokens must remain protected by HttpOnly cookies.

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

| Problem | Recommended Action |
|---|---|
| Python version is incorrect | Install Python 3.12 and verify `python --version` |
| Node.js is missing | Install a compatible Node.js version |
| PowerShell blocks scripts | Use the documented `powershell -ExecutionPolicy Bypass -File .\setup.ps1` command |
| `package.json` is missing | Confirm the complete frontend folder was cloned |
| `npm ci` fails | Check the committed `package-lock.json` and npm error output |
| Backend dependencies are missing | Rerun `setup.ps1` from the repository root |
| Port 3000 or 8000 is occupied | Stop the conflicting process or configure an alternative port |
| PostgreSQL connection fails | Verify the database service, credentials, URL encoding, and connection URL |
| `TEST_DATABASE_URL is not configured.` | Configure `TEST_DATABASE_URL` in `backend/.env` and run tests from the backend directory |
| Unsafe testing database configuration | Ensure the test URL points to the dedicated local PostgreSQL database named `sitediary_test` |
| Test database does not exist | Create `sitediary_test` using PostgreSQL administration tools |
| Database tables are missing | Apply the appropriate Alembic migrations |
| Test database tables are missing | Run `python -m alembic -x env=test upgrade head` from the activated backend environment |
| Multiple Alembic heads | Coordinate migration integration with the team before applying further changes |
| `NEXT_PUBLIC_API_URL` is not configured | Set the variable in `frontend/.env.local` and restart the frontend |
| Frontend cannot reach the API | Check that FastAPI is running and review API/CORS configuration |
| HTTP 401 Unauthorized | Verify that the user has a valid authenticated session |
| HTTP 403 Forbidden | Check the CSRF token and relevant authorization requirements |
| HTTP 409 Conflict | Review the returned error and resolve the request or resource conflict |
| Login cookie is not available locally | Verify `COOKIE_SECURE=false` for local HTTP development |
| Ruff checks fail | Review and correct the reported linting or formatting issues |
| Git push is rejected | Fetch remote changes and resolve conflicts without force-pushing |
| API key is missing | Request approved credentials securely from the team leader |

### Troubleshooting Backend Tests

If the test suite reports:

```text
RuntimeError: TEST_DATABASE_URL is not configured.
```

Verify that `backend/.env` contains:

```dotenv
TEST_DATABASE_URL=postgresql+psycopg://sitediary:change-me@localhost:5432/sitediary_test
```

Replace the placeholder password with your actual local database password.

From the backend directory, apply the test migrations:

```powershell
.\.venv\Scripts\python.exe -m alembic -x env=test upgrade head
```

Then rerun the tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Do not point `TEST_DATABASE_URL` to the development or production database to bypass configuration errors.

For unresolved setup problems, share the relevant terminal error with the team, excluding secrets.

---

## 15. Deployment

The planned production infrastructure is:

| Service | Platform |
|---|---|
| Frontend | Vercel |
| Backend | Render |
| Database | Render PostgreSQL |
| Private file storage | Cloudflare R2 |
| AI processing | OpenAI API |

### Deployment Requirements

Before production deployment, the team must verify:

- Production environment variables.
- Secure management of application secrets.
- Database migrations and connectivity.
- HTTPS configuration.
- Secure session cookies.
- Frontend and backend origin configuration.
- CSRF protection.
- Project-based authorization.
- Private file-storage access.
- File upload validation.
- Login rate limiting.
- Trusted reverse proxy configuration.
- Application logging and error handling.
- End-to-end application functionality.
- Applicable automated tests and production builds.

### Trusted Proxy Configuration

The backend currently identifies the source IP address using the incoming request's client information.

During deployment, the team must verify how Render forwards client IP information to the FastAPI application.

Trusted proxy configuration must be reviewed to ensure that:

- Login rate limiting uses appropriate client IP information.
- Requests from different users are not incorrectly grouped under a shared proxy address.
- Untrusted clients cannot bypass rate limits by supplying arbitrary forwarded headers.

This improvement is scheduled for SDA-21 — application integration and deployment configuration.

Do not blindly trust forwarded headers or configure unrestricted proxy trust without validating the deployment environment.

### Production Readiness

Authentication and project management are integrated into `dev`, but the complete application is not yet production-ready.

Production deployment must occur only after the required features are integrated, tested, reviewed, and accepted by the team.

---

## 16. Project Documentation

The team follows the TechTalks documentation process.

The primary documents are:

- [SDA-10 — Defect registration](docs/SDA-10.md) covers the engineer workflow, API, migrations, screenshots and tests.
- **Product Requirements Document (PRD):** Defines product goals, scope, features, acceptance criteria, and business rules.
- **Technical Design Document (TDD):** Defines architecture, technology choices, database design, interfaces, security, and technical decisions.
- **Feature Ownership Document:** Records implementation responsibilities and collaboration arrangements.
- **README.md:** Provides development setup, installation, testing, security, and collaboration instructions.
- **Jira Board:** Tracks sprint tasks, feature ownership, dependencies, and development progress.
- **Sprint Reports:** Document completed work, ongoing implementation, blockers, and upcoming priorities.

The team uses Notion for project documentation and Jira for development planning and progress tracking.

All implementation changes must remain consistent with the agreed project requirements.

Significant architectural changes, API contract changes, database changes, and security decisions must be discussed and documented before integration.

---

## 17. Team Communication

All team members are expected to:

- Communicate progress and blockers clearly.
- Keep assigned Jira issues updated.
- Coordinate changes to shared components.
- Communicate directly with teammates when implementation dependencies exist.
- Keep feature branches up to date.
- Review teammates' pull requests.
- Respond to relevant review comments.
- Document important implementation decisions.
- Follow the agreed PRD and TDD.
- Raise integration or security issues early.
- Participate in integration and testing activities.

Developers are responsible for their assigned features while remaining accountable for the successful integration of the complete application.

**Team Leader:** Khalil Sleiman

**Repository:** https://github.com/khalilsleiman/techtalks-sitediary-ai

---

**SiteDiary AI — TechTalks Python Development Internship, November 2026**

*Built collaboratively by Khalil Sleiman, Hadi Faraj, Asaad Nassar, and Karim Kanaan.*
