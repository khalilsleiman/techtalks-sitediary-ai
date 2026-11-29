# Project and area contract

This feature implements PRD R1 and TDD API-01 through API-04. It covers project and area creation and authorized viewing. The TDD supplies explicit fields for “relevant details”: project name, ID, creator, creation time and status. Separate membership administration, project/area deletion, and defect workflows belong to other tickets.

| Method | Route | Access and result |
| --- | --- | --- |
| GET | `/projects` | Active members see their projects and per-project role. An account with zero memberships gets an empty list. |
| POST | `/projects` | An active account with the trusted engineer creation grant supplies `{"name":"Beirut North"}`. The server creates the project and first engineer membership in one PostgreSQL transaction. Returns 201. |
| GET | `/projects/{id}` | Active project members receive the project details and active areas. |
| GET | `/projects/{id}/areas` | Active project members receive the project's active structured locations. |
| POST | `/projects/{id}/areas` | An active engineer in a writable project supplies `{"building":"Block A","floor":"3","room":"Bedroom","grid_line":"C4"}`. Only building is required. Returns 201 with the canonical project ID, area ID, fields and display label. |

Writes require an authenticated cookie session, a matching `X-CSRF-Token` and a UUID `Idempotency-Key`. For a manual Swagger demo sign in through `POST /auth/login`, use the readable `site_project_csrf` cookie as the token and generate a key with `[guid]::NewGuid()` in PowerShell. Replay the same key with the same normalized payload to retrieve the original result. Different actions or payloads with that key return 409. A new key can create a different project with the same name. Access is rechecked before replay. Client-supplied ownership, project IDs in area bodies and unknown fields are rejected.

Text fields are trimmed. Missing, empty or whitespace-only required values and invalid field types return 422. Optional location text can be omitted or null. The API rejects blank optional text. A foreign key binds every area to its project. A missing or invalid session returns 401, a prohibited action on a visible project returns 403, and an inaccessible project returns 404. Archived projects remain readable and return 409 for new areas.

## Run automated tests

Use a dedicated PostgreSQL 17 test database. The backend tests create a temporary schema, apply migrations, exercise the real application with HTTPX through FastAPI TestClient, and remove the schema. From the repository root:

```powershell
$env:TEST_DATABASE_URL = 'postgresql+psycopg://your_user:your_password@localhost:5432/your_test_db'
.\backend\.venv\Scripts\python.exe -m pytest backend/tests -q
cd frontend
npm run lint
npm run typecheck
npm run build
```

To run the browser tests against the seeded native development environment, set `DEMO_PASSWORD` in the same terminal, run `npx playwright install chromium`, then `npm run test:e2e` from `frontend/`. For the Docker demo set `DEMO_BASE_URL=http://localhost:3010` first. Browser tests write synthetic projects and areas into the demo.

The backend suite checks eligible creation, atomic creator membership, independent project access, stored details, read-only contractors, outsider denial, revocation, archived projects, malformed values, wrong-project input, CSRF and concurrent retries. The browser suite exercises registration, persistence after refresh, area creation by a project engineer, and contractor viewing.

**Local verification:** 22 PostgreSQL-backed API tests and two Chromium browser tests passed. The Next.js production build and strict TypeScript check passed. Hosted CI, team review and private-repository integration are pending.
