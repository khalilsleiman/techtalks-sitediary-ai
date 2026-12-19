# SiteDiary AI — Defect Inspection & Reporting

**TechTalks | November 2026 | Python Development Internship**

SiteDiary AI is a web-based construction defect inspection and reporting system designed to help engineers and contractors manage defects efficiently.

The application enables authorized engineers to register construction defects, upload photographs, assign contractors, review repair evidence, track defect status, and generate PDF reports. Optional AI assistance provides draft observations and descriptions, while engineers retain full control over final decisions.

The complete defect-management workflow remains functional without AI.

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
| File storage | Cloudflare R2 |
| AI integration | OpenAI API — GPT-4.1 mini |
| PDF generation | ReportLab |
| Backend testing | pytest, HTTPX |
| Frontend testing | Playwright (planned) |
| CI/CD | GitHub Actions |
| Frontend hosting | Vercel |
| Backend hosting | Render |
| Database hosting | Render PostgreSQL |

**Current status:** The repository contains the initialized Next.js frontend, FastAPI backend scaffold, dependency configuration, and setup automation. Authentication, database models, migrations, defect workflows, AI integration, and PDF reporting will be developed progressively.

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
│   ├── tests/
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   └── .env.example
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   └── app/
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
| `backend/app/core` | Application configuration and shared security utilities |
| `backend/app/models` | Database models |
| `backend/app/schemas` | Request and response validation |
| `backend/app/services` | Business logic and external integrations |
| `backend/tests` | Backend automated tests |
| `frontend/src/app` | Next.js pages, layouts, and application routes |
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
| PostgreSQL | Version 17, required when database-backed features are implemented |

### Verify Installed Tools

Open PowerShell or the VS Code terminal:

```powershell
git --version
python --version
node --version
npm --version
```

Ensure all commands execute successfully.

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

GitHub access is required because the repository is private.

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

---

## 6. Environment Configuration

Application secrets and local settings must not be committed to GitHub.

The repository provides example environment files.

### Backend Configuration

From the repository root:

```powershell
Copy-Item .\backend\.env.example .\backend\.env
```

### Frontend Configuration

```powershell
Copy-Item .\frontend\.env.example .\frontend\.env.local
```

Edit the generated files to match your local development environment.

### Environment Variables

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `SESSION_SECRET` | Secret used for session-related security |
| `FRONTEND_ORIGIN` | Allowed frontend origin |
| `OPENAI_API_KEY` | Backend-only OpenAI API credential |
| `OPENAI_MODEL` | Selected AI model |
| `R2_*` | Cloudflare R2 storage configuration |
| `NEXT_PUBLIC_API_URL` | Frontend API base URL |

Only configure external service credentials when the relevant integration is implemented and approved for use.

Never commit `.env`, `.env.local`, API keys, database passwords, or other secrets.

### Inspection photographs (SDA-11)

New drafts require at least one inspection photograph. Engineers can append photographs when editing a draft. Each save accepts up to five still JPEG or PNG files, with limits of 10 MiB and 24 megapixels per file.

See the [SDA-11 guide](docs/SDA-11.md) for private Cloudflare R2 configuration, multipart requests, previews, conflict recovery, evidence retention and tests. Use its registration example on branches that include SDA-11.

---

### Engineer approval (SDA-12)

In an active project, expand a Draft defect and select **Review for approval**. Review its site area and original photographs, confirm the final description, optionally enter a category, and select **Approve defect**. A legacy draft without original evidence can be completed through **Edit Draft**. Manual approval works without an OpenAI key.

`POST /defects/{defect_id}/approval` requires an authenticated project engineer, CSRF token, UUID `Idempotency-Key`, positive `expected_version` and nonblank `description`. A successful approval saves the confirmed text, changes Draft to Approved, and records the engineer and timestamp in the same transaction. The initial contractor assignment transition starts from Approved. If the review is stale, reload the latest defect before confirming again.

### Optional AI observations (SDA-13)

See the [SDA-13 guide](docs/SDA-13.md) for photo privacy, API examples, engineer review, retries, manual fallback and tests.

Apply the database migrations from `backend` with `python -m alembic upgrade head`. To enable generation, set `OPENAI_API_KEY` in the backend environment and restart the API. `OPENAI_MODEL` defaults to `gpt-4.1-mini` and can be set to a vision model supporting JSON output. Leave the key empty for manual operation.

Sign in as a project engineer, expand a saved Draft with original JPEG or PNG evidence, and open **AI observations (optional)**. Select an original photograph and choose **Generate observations**. The backend sends the selected metadata-stripped photograph and saved defect description to OpenAI. The form displays observations, an optional category, and editable proposed wording. **Accept and save draft text** applies only the reviewed description. **Discard suggestion** preserves the existing description. Approval remains a separate action.

The project-scoped defect API exposes `POST /projects/{project_id}/defects/{defect_id}/suggestions` with `photo_id`, `expected_version`, CSRF and `X-Request-ID`. Reuse the request ID for a network retry. Review through `PATCH .../suggestions/{suggestion_id}` with CSRF and either `{"decision":"rejected"}` or `{"decision":"accepted","description":"Reviewed wording"}`. Requests to OpenAI use a 20-second SDK timeout with automatic retries disabled. Missing configuration, unreadable evidence or provider failures leave the draft available for manual editing.

## 7. Running the Application

After completing the dependency installation, start the backend and frontend in separate terminals.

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

### Terminal 2 — Start the Frontend

Open a new terminal from the repository root:

```powershell
cd frontend
npm run dev
```

Open:

http://localhost:3000

The frontend and backend currently run as separate development servers.

**Note:** Starting both servers is separate from the one-command dependency installation. The application is not yet fully integrated.

---

## 8. Database Configuration

SiteDiary AI uses PostgreSQL 17.

Database-backed features will require a local PostgreSQL instance or an approved shared development database.

### Create a Development Database

Using PostgreSQL administration tools or `psql`, create a development role and database:

```sql
CREATE USER sitediary WITH PASSWORD 'replace-with-a-strong-local-password';
CREATE DATABASE sitediary OWNER sitediary;
```

Configure the backend `DATABASE_URL` using the corresponding credentials.

Database models and Alembic migrations will be added as the relevant features are developed.

**Important:** The initial FastAPI health endpoint does not require a database connection. A successful health check does not confirm PostgreSQL connectivity.

---

## 9. Testing and Quality Assurance

All features must be tested before being merged into the main branch.

### Backend Tests

From the repository root:

```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend/tests -q
```

### Frontend Production Build

```powershell
cd frontend
npm run build
```

### Frontend Dependency Security Audit

```powershell
cd frontend
npm audit
```

Production-only dependency audit:

```powershell
npm audit --omit=dev
```

At initial setup, the production dependency audit reported zero vulnerabilities, while development-tool dependencies had outstanding high-severity advisories. These require continued review and remediation.

Do not run `npm audit fix --force` without reviewing the resulting dependency changes and verifying compatibility.

### Browser Testing

Playwright is planned for end-to-end testing. Its configuration and browser dependencies will be added and verified before browser tests become part of the required workflow.

### Continuous Integration

GitHub Actions will be used to automate applicable tests and quality checks. Required CI checks will be expanded as the project develops.

---

## 10. Git and GitHub Collaboration

The team uses GitHub for source control, feature development, code review, and integration.

### Branching Strategy

The `main` branch is the team's stable integration branch.

Developers should not push unfinished features directly to `main`.

Each developer creates a separate branch for an assigned feature.

### Step 1 — Update Your Local Main Branch

```powershell
git checkout main
git pull origin main
```

### Step 2 — Create a Feature Branch

Example:

```powershell
git checkout -b feature/defect-registration
```

### Step 3 — Implement and Test the Feature

Develop the required frontend, backend, database, and testing changes according to the approved PRD and TDD.

### Step 4 — Commit Changes

```powershell
git add .
git commit -m "feat: implement defect registration"
```

Before committing, verify that no credentials, generated environments, or unnecessary files are included.

### Step 5 — Push the Feature Branch

```powershell
git push -u origin feature/defect-registration
```

### Step 6 — Create a Pull Request

Open GitHub and create a pull request targeting `main`.

The pull request should include:

- A description of the implemented feature
- Relevant tests and their results
- Screenshots for user-interface changes
- Database migration details, if applicable
- Known limitations or integration considerations

Request review from at least one other team member before merging.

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

This keeps local environments consistent with the repository.

Do not commit `node_modules`, `.venv`, or other generated dependency directories.

---

## 12. Feature Completion Requirements

A feature is considered ready for review when it:

- Meets the approved PRD and TDD requirements.
- Includes the necessary frontend, backend, and database changes.
- Validates inputs and handles errors appropriately.
- Enforces authentication and authorization where required.
- Protects private photographs and sensitive information.
- Maintains correct defect status transitions and audit history.
- Includes relevant automated tests.
- Passes applicable build and quality checks.
- Is documented and submitted through a pull request.

A feature is considered complete only after review, successful integration, and acceptance by the team.

---

## 13. Security and Privacy

Security is a core requirement of SiteDiary AI.

The implementation must enforce:

- Project-based access control for engineers and contractors.
- Backend authorization for protected operations.
- Secure server-side sessions and CSRF protection.
- Private storage of defect photographs and repair evidence.
- Backend-only access to OpenAI and storage credentials.
- Validation of uploaded files.
- Accurate status history and audit records.
- Engineer review of all AI-generated suggestions.

AI assistance must remain optional and must never automatically approve or verify construction repairs.

Use synthetic project data and photographs during development unless appropriate authorization and privacy safeguards are established.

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
| PostgreSQL connection fails | Verify the database service, credentials, and connection URL |
| Frontend cannot reach the API | Check that FastAPI is running and review API/CORS configuration |
| Git push is rejected | Pull or fetch remote changes and resolve conflicts without force-pushing |
| API key is missing | Request approved credentials securely from the team leader |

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

Deployment configuration, production authentication, HTTPS cookies, CSRF protection, authorization, file-storage security, and service limits must be reviewed and tested before production use.

The current repository is a development scaffold and is not production-ready.

---

## 16. Project Documentation

The team follows the approved TechTalks documentation process.

The primary documents are:

- [SDA-10 — Defect registration](docs/SDA-10.md) covers the engineer workflow, API, migrations, screenshots and tests.
- [SDA-12 — Engineer approval](docs/SDA-12.md) covers evidence review, approval requests, audit history and conflict recovery.
- **Product Requirements Document (PRD):** Defines product goals, scope, features, and business rules.
- **Technical Design Document (TDD):** Defines architecture, technology choices, interfaces, security, and technical decisions.
- **Feature Ownership Document:** Records implementation responsibilities and collaboration arrangements.
- **README.md:** Provides development setup, installation, testing, and collaboration instructions.

All implementation changes must remain consistent with the approved project requirements.

---

## 17. Team Communication

All team members are expected to:

- Communicate progress and blockers clearly.
- Coordinate changes to shared components.
- Keep feature branches up to date.
- Review teammates' pull requests.
- Document important implementation decisions.
- Raise integration or security issues early.

**Team Leader:** Khalil Sleiman

**Repository:** https://github.com/khalilsleiman/techtalks-sitediary-ai

---

**SiteDiary AI — TechTalks Python Development Internship, November 2026**

*Built collaboratively by Khalil Sleiman, Hadi Faraj, Asaad Nassar, and Karim Kanaan.*
