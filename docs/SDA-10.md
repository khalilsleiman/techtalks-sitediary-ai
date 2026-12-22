# SDA-10 · Defect registration

Engineers use the **Defect register** on a project’s details page to record site observations, inspect saved defects and correct drafts. Each record has a stable UUID and a human-readable reference such as `SDA-DEF-000001`. PostgreSQL allocates references across projects. Gaps are possible after a rollback.

## Register, view and edit

1. Sign in and open **Projects**. Select an active project where your role is **Engineer**. If the project has no active site areas, add one first.
2. Select **Register defect**, check the selected site area, enter the description, attach at least one JPEG or PNG and select **Save Draft**. The form initially selects the first active area.
3. Expand the reference in the register to see its status, description, location and creation date. New defects start at **Draft**, version 1. The register lists the newest records first.
4. Select **Edit Draft**, change the description or site area, then **Save Draft**. The reference stays the same. **Cancel** discards unsaved changes. Archived projects are read-only.

The original SDA-10 screenshots predate the [SDA-11 photo controls](SDA-11.md#workflow).

[Registration](screenshots/sda-10-register.png) · [Draft details](screenshots/sda-10-details.png) · [Editing](screenshots/sda-10-edit.png) · [Validation](screenshots/sda-10-validation.png)

## API and permissions

Use the FastAPI origin, normally `http://localhost:8000`. Sign in with a JSON email and password at `POST /auth/login`. Keep the HttpOnly `sitediary_session` cookie for every call. Read the `X-CSRF-Token` response header at login or recover it with `GET /auth/me`. The browser client sends cookies with credentials enabled.

For this workflow, use an active account with active, non-removed engineer membership in the specified project. The engineer who registered a defect and other engineers on that project can edit it. Writes additionally require an active project, the CSRF header and a UUID `X-Request-ID`. Use a fresh request ID for each operation. Repeating the same write with the same ID and actor returns its saved response. Reusing the ID with different input returns 409.

| Method | Path | Success |
| --- | --- | --- |
| GET | `/projects/{project_id}/defects` | 200, array of project defects |
| POST | `/projects/{project_id}/defects` | 201, created draft |
| GET | `/projects/{project_id}/defects/{defect_id}` | 200, one defect |
| PATCH | `/projects/{project_id}/defects/{defect_id}` | 200, updated draft |

Use UUIDs in the path. Get project IDs from `GET /projects` and area IDs from `GET /projects/{project_id}/areas`. Use the returned defect `id` in the detail path. Each defect response includes `id`, `reference_code`, `project_id`, `area_id`, `created_by`, `created_at`, `description`, `status` and `version`.

Register with multipart `area_id`, `description` and one or more `photos` parts. The area must be active and belong to the project. The description must contain 1–4,000 characters after trimming. Blank descriptions and NUL characters are invalid. PATCH requires a positive integer `expected_version` and a change to `description` or `area_id`, or new photographs. Use JSON for text or area edits and multipart when attaching files. Omit unchanged fields. A supplied area must be active, even on edit. An existing inactive area can remain on a description-only edit. Both schemas reject null values and extra fields such as `status`.

### Example requests

Use the [multipart registration example](SDA-11.md#example-with-httpx) to create a synthetic draft. To read and edit it from PowerShell, use your local engineer account and replace both sample UUIDs with the project and draft IDs.

```powershell
$api = 'http://localhost:8000'
$account = Get-Credential -Message 'Enter your local engineer email and password'
$login = Invoke-WebRequest -UseBasicParsing -SessionVariable session -Method Post `
  -Uri "$api/auth/login" -ContentType 'application/json' -Body (@{
    email = $account.UserName
    password = $account.GetNetworkCredential().Password
  } | ConvertTo-Json)
$headers = @{
  'X-CSRF-Token' = $login.Headers['X-CSRF-Token']
  'X-Request-ID' = [guid]::NewGuid().ToString()
}
$projectId = '8cb19c10-d849-482a-8e97-d449a8ba9137'
$register = "$api/projects/$projectId/defects"
$draftId = '2d221bb6-6136-47ea-b9cc-a898250876dc'
Invoke-RestMethod -WebSession $session -Uri $register
$detail = "$register/$draftId"
$current = Invoke-RestMethod -WebSession $session -Uri $detail
Invoke-RestMethod -WebSession $session -Method Patch -Uri $detail `
  -Headers $headers -ContentType 'application/json' -Body (@{
    expected_version = $current.version
    description = 'Hairline crack extends 30 cm above the east doorway.'
  } | ConvertTo-Json)
```

| HTTP response | What to check |
| --- | --- |
| 401 | Sign in again with an active account. |
| 403 | Check the project role and CSRF token. |
| 404 | Verify membership and that the defect belongs to the project. |
| 409 | Check for an archived project, non-Draft status, stale version or reused request ID. |
| 422 | Check UUIDs, request headers, required fields, area eligibility and version format. |

## Persistence and concurrency

Apply the Alembic chain in order after the request receipt revision `76e20a9cdaf7`.

- `67a2b8d194ce` creates `defect_reference_seq` and `defects` (model `Defect`). Unique references and composite foreign keys tie the area and creator membership to the project.
- `b2a4d6c8e0f1` creates `defect_status_history` (model `DefectStatusHistory`) and backfills creation events using the original creator and timestamp. Each defect has unique, positive sequence numbers.

The registration transaction saves the defect, sequence 1 event (no previous status → Draft, actor and timestamp) and `RequestReceipt` together. An audit failure rolls back all three. Description and area edits leave status unchanged and do not append status events. SDA-10 has no public history endpoint.

PATCH locks the defect row and checks its current status and version before updating. Each accepted edit increments the version. A stale write returns 409 and leaves the newer draft intact. Review any unsaved changes and select **Reload Latest Draft** to reconcile the newer area, version and photographs before saving again. See [SDA-11 PR #10](https://github.com/khalilsleiman/techtalks-sitediary-ai/pull/10).

## Local setup

Use Python 3.12, PostgreSQL 17 and Node.js 22 LTS or compatible. Follow README sections 5–8 to install dependencies, create local environment files and provision the development database. Configure a private nonproduction bucket using the [SDA-11 storage instructions](SDA-11.md#configuration-and-migration). Keep local settings out of Git.

- In `backend/.env`, set `DATABASE_URL` for your local `sitediary` database, a private `SESSION_SECRET`, `FRONTEND_ORIGIN=http://localhost:3000` and `COOKIE_SECURE=false` for local HTTP only.
- In `frontend/.env.local`, set `NEXT_PUBLIC_API_URL=http://localhost:8000`. Use the same hostname for both services.
- From the repository root, migrate the local development database and provision a synthetic engineer if needed.

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe create_test_user.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

In a second terminal, run `npm run dev` from `frontend`. Open [the login page](http://localhost:3000/login) with the account printed by the script and the password you chose. Create a project to obtain engineer membership, then add a site area.

## Tests

Create a separate, disposable PostgreSQL database named **sitediary_test** owned by your test role. Never point tests at development, shared or production data. From the repository root in a fresh PowerShell terminal, substitute your test credentials. Both URLs below apply only to this test shell.

```powershell
cd backend
$env:TEST_DATABASE_URL = 'postgresql+psycopg://TEST_USER:TEST_PASSWORD@localhost:5432/sitediary_test'
$env:DATABASE_URL = $env:TEST_DATABASE_URL
.\.venv\Scripts\python.exe -m alembic -x env=test upgrade head
.\.venv\Scripts\python.exe -m alembic -x env=test current
.\.venv\Scripts\python.exe -m pytest -q
cd ../frontend
npm run lint
npm run build
```

For focused checks run `.\.venv\Scripts\python.exe -m pytest tests/test_defect_registration.py -q` from `backend`. To check the UI, save a draft, refresh and verify the reference and description. Open it in two tabs, edit in both and confirm the second save shows a conflict.

SDA-10 depends on SDA-7 sessions and project roles and SDA-8 project and area management (merged into `dev` in [PR #3](https://github.com/khalilsleiman/techtalks-sitediary-ai/pull/3)). SDA-11 adds mandatory photographs for new defects. Registration uses private storage and works without AI credentials.
