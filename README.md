# SiteDiary AI — Defect Inspection & Reporting

**TechTalks · November 2026 · Python Development**

SiteDiary AI helps construction teams record defects, attach photographs, assign contractors, review repair evidence, and export PDF reports. Engineers may optionally request AI-generated draft observations; engineers remain responsible for reviewing all suggestions, and the manual workflow works without AI.

## Team and development workflow

- **Team lead:** Khalil Sleiman
- **Developers:** Hadi Faraj, Asaad Nassar, Karim Kanaan
- **Development style:** Feature-based. Each developer implements their feature end-to-end (UI, API, database, tests). See [feature ownership](docs/FEATURE_OWNERSHIP.md).
- **Branch policy:** `main` is protected; create a feature branch, open a pull request, and request review before merging.

## Stack

| Layer | Technology |
| --- | --- |
| UI | Next.js 16, React 19, TypeScript 5, Tailwind CSS 4 |
| API | Python 3.12, FastAPI, Uvicorn |
| Database | PostgreSQL 17, SQLAlchemy 2, Alembic, Psycopg 3 |
| Sessions | PostgreSQL-backed server-side sessions, HTTP-only cookies, CSRF/origin protection (to be implemented) |
| Media | Cloudflare R2 private bucket (integration to be implemented) |
| AI | OpenAI API, initial model selection GPT-4.1 mini (optional; integration to be implemented) |
| PDF | ReportLab (report implementation pending) |
| Tests | pytest, HTTPX, Playwright, GitHub Actions |
| Hosting | Vercel (UI), Render (API and PostgreSQL) |

**Status:** This repository is a setup scaffold, **not** a completed application. Authentication, database migrations, authorization, upload controls, AI integration, reporting, and end-to-end tests still need to be implemented and reviewed.

## Prerequisites (each teammate)

1. Git and GitHub access.
2. Python **3.12** and pip.
3. Node.js **22 LTS or later compatible with Next.js 16** and npm.
4. PostgreSQL **17** (local installation or an approved shared development instance).
5. A code editor (VS Code recommended).

Check: `git --version`, `python --version` (Windows: `py -3.12 --version`), `node --version`, `npm --version`, `psql --version`.

## 1. Clone the repository

```bash
git clone <YOUR-GITHUB-REPOSITORY-URL>
cd <YOUR-REPOSITORY-FOLDER>
```

Replace the placeholders with the actual GitHub URL and folder name.

## 2. Set up the backend

From the repository root:

**Windows PowerShell**

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload --port 8000
```

**macOS / Linux**

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
cp .env.example .env
python -m uvicorn app.main:app --reload --port 8000
```

Open `http://localhost:8000/health` (expected: `{"status":"ok"}`) and `http://localhost:8000/docs` for Swagger UI. Stop with Ctrl+C.

Run tests from `backend/` with the virtual environment active:

```bash
python -m pytest -q
```

## 3. Set up the frontend

The frontend is **not yet generated** in this starter bundle. To scaffold it once (ideally by the repository maintainer), from the repository root:

```bash
npx create-next-app@16 frontend-app --ts --tailwind --eslint --app --use-npm --no-src-dir
```

Then move the generated application's files into `frontend/` (including hidden config files) **without overwriting** `frontend/.env.example` or `frontend/README.md`. Remove the temporary `frontend-app/` folder once complete. Commit the generated `frontend/package.json` and `frontend/package-lock.json` to Git. Do not commit `node_modules/`.

Every teammate then runs:

```bash
cd frontend
npm ci
```

On first setup, if the lockfile has not yet been committed, the maintainer runs `npm install` to create it and commits it. After that, everyone uses `npm ci`.

Copy `frontend/.env.example` to `frontend/.env.local` (PowerShell: `Copy-Item .env.example .env.local`; macOS/Linux: `cp .env.example .env.local`). Then:

```bash
npm run dev
```

Open `http://localhost:3000`.

For browser tests, install Playwright after adding it as a development dependency to the generated frontend:

```bash
npm install -D @playwright/test
npx playwright install
```

Commit the updated frontend package manifest and lockfile. Browser tests will be added as features are built.

## 4. Configure PostgreSQL

Create a local PostgreSQL role and database (run in `psql` as an administrator):

```sql
CREATE USER sitediary WITH PASSWORD 'change-me';
CREATE DATABASE sitediary OWNER sitediary;
```

Set `DATABASE_URL` in `backend/.env` to match your local credentials. The database schema and Alembic migration files have **not** been created yet. Do not assume the app already connects to PostgreSQL; the current `/health` endpoint does not use the database.

## 5. Environment variables and secrets

- Copy `.env.example` files; never commit `.env` or `.env.local`.
- `DATABASE_URL`: PostgreSQL connection string.
- `SESSION_SECRET`: strong randomly generated secret for future session signing / security use.
- `FRONTEND_ORIGIN`: permitted frontend origin for future CORS and CSRF configuration.
- `R2_*`: Cloudflare R2 private-bucket credentials and name (only when integration is implemented).
- `OPENAI_API_KEY`: backend-only key (only when AI integration is implemented).
- `OPENAI_MODEL`: selected AI model; verify access, pricing, and image input compatibility before integration.
- `NEXT_PUBLIC_API_BASE_URL`: browser-visible backend URL; **never** put secrets in `NEXT_PUBLIC_` variables.

For a shared development environment, ask the team lead for approved credentials through a secure channel. Do not paste secrets into GitHub issues or chat screenshots.

## 6. Git workflow — feature by feature

```bash
git checkout main
git pull origin main
git checkout -b feature/defect-registration
# Make and test your changes
git add .
git commit -m "feat: add defect registration"
git push -u origin feature/defect-registration
```

Open a GitHub pull request against `main`. Include what changed, test results, screenshots for UI changes, and migration notes if the database changed. Request at least one teammate review. Avoid direct pushes to `main`.

Use short, descriptive branches such as `feature/project-access`, `feature/contractor-verification`, `feature/ai-assistance`, or `fix/defect-status`.

## 7. Definition of done for a feature

- Matches the approved PRD and TDD.
- Implements required UI, API, and data changes.
- Validates inputs and enforces authentication, project membership, and role permissions.
- Does not expose private photographs or API credentials.
- Records audit information for status transitions where applicable.
- Includes tests and passes the relevant checks.
- Is documented and reviewed through a pull request.

## 8. Common problems

- `python` is not 3.12: use `py -3.12` on Windows or `python3.12` on macOS/Linux.
- Virtual environment not active: activate `.venv` before installing/running backend commands.
- PowerShell blocks activation: use `.venv\Scripts\python.exe` directly instead of changing system policy.
- `npm ci` fails because the lockfile is missing: the maintainer must generate and commit `package-lock.json` first.
- PostgreSQL connection fails: check that the service is running and `DATABASE_URL` matches the local role/password/database.
- Browser cannot call the API: ensure backend is running and check CORS/CSRF configuration once those features are implemented.

## Project structure

```text
sitediary-ai/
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
├── frontend/                 # Next.js app generated as a separate setup step
├── docs/
│   └── FEATURE_OWNERSHIP.md
├── .github/workflows/
├── .gitignore
└── README.md
```

## Deployment and safety

Production hosting is planned on Vercel, Render, and Cloudflare R2. Production configuration, HTTPS cookies, CSRF, project authorization, upload limits, and service secrets must be reviewed before exposing the application to real users. Use synthetic data during development.
