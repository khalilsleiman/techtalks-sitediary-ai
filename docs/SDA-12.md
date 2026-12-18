# SDA-12 — Engineer defect approval

## Review a draft

1. In an active project, expand a **Draft** in the defect register. Check the location and each original inspection photograph. Use **Edit Draft** to correct the location or append missing evidence before review.
2. Select **Review for approval**. Enter the final description and optionally a category. Manual approval works with AI disabled.
3. Confirm that you reviewed the area, photographs and final text. Editing either field clears the confirmation. Select **Approve defect** once. The controls are disabled while the request is pending.
4. The register shows **Approved** with the final text and the original photographs. Draft editing and approval actions disappear. Contractor assignment is a separate operation.

Any active engineer on the project can approve, including a colleague of the author. The API checks membership and project status even on retries. Contractors, removed or inactive members and engineers outside the project cannot approve.

[Review](screenshots/sda-12-review.png) · [Validation](screenshots/sda-12-validation.png) · [Stale review](screenshots/sda-12-conflict.png) · [Approved](screenshots/sda-12-approved.png)

## API

Use the session cookie from `POST /auth/login`. Read the `X-CSRF-Token` response header on login or `GET /auth/me`. Keep both values private. The following examples use an authenticated browser session on the local frontend.

| Request | Purpose |
| --- | --- |
| `GET /projects/{project_id}/defects` | List visible defects and statuses. |
| `GET /projects/{project_id}/defects/{defect_id}` | Read the saved description, area, status and version. |
| `GET /projects/{project_id}/defects/{defect_id}/photos` | List inspection photographs. |
| `GET /defects/{defect_id}/photos/{photo_id}` | Preview private evidence through the API. |
| `POST /defects/{defect_id}/approval` | Approve the reviewed draft. |

After replacing the two IDs, load the current defect and review its evidence before submitting.

```js
const api = "http://localhost:8000";
const projectId = "<project UUID>";
const defectId = "<defect UUID>";
const session = { credentials: "include" };
const me = await fetch(api + "/auth/me", session);
const path = api + "/projects/" + projectId + "/defects/" + defectId;
const current = await fetch(path, session);
if (!me.ok || !current.ok) throw new Error("Check sign-in and project access");
const draft = await current.json();
const photos = await (await fetch(path + "/photos", session)).json();
console.log(draft, photos);
```

```js
const key = crypto.randomUUID();
const request = {
  ...session,
  method: "POST",
  headers: {
    "Content-Type": "application/json",
    "X-CSRF-Token": me.headers.get("X-CSRF-Token"),
    "Idempotency-Key": key
  },
  body: JSON.stringify({
    expected_version: draft.version,
    description: "Diagonal crack above the east stairwell landing.",
    category: "Concrete"
  })
};
const result = await fetch(api + "/defects/" + defectId + "/approval", request);
console.log(result.status, await result.json());
```

For a version 1 draft, a successful response has HTTP status 200 and this shape.

```json
{
  "success": true,
  "data": {
    "defect_id": "7d3c3c40-fac7-4140-97c0-2611e1d164ce",
    "description": "Diagonal crack above the east stairwell landing.",
    "category": "Concrete",
    "status": "Approved",
    "version": 2
  }
}
```

- `expected_version` must be a positive integer matching the reviewed version.
- `description` requires 1–4,000 characters after trimming. Omit `category`, use `null` or provide nonblank text. Both fields reject NUL characters. Extra fields are rejected.
- A project-matched site area is required by the database. At least one original photo row must have `submission_id IS NULL`. Approval leaves the files and their metadata in place.

| HTTP | Meaning and recovery |
| --- | --- |
| 401 | Sign in again. |
| 403 | Check CSRF and engineer permissions. A contractor with visibility still cannot approve. |
| 404 | The defect is absent or hidden from this account, including inactive memberships. |
| 409 | The project is archived, the defect left Draft, the version changed or a key was reused with different input. Check the latest state before trying again. |
| 422 | Correct invalid fields or headers, or attach missing evidence through draft editing. |

## Concurrent reviews and audit history

If another edit wins, copy any unsaved text before selecting **Reload latest defect**. This replaces the review, refreshes locations and photographs, and requires fresh confirmation for a changed draft. If another engineer approved it, the register shows the new status and closes the review.

For an uncertain network response, retry the same request with the same UUID. The same authorized actor and normalized payload receive the saved response. Read the defect again for its current status. A new review uses a new key. Two different approvals cannot both succeed.

The service locks membership, project and defect in that order and refreshes locked state. PostgreSQL `FOR NO KEY UPDATE` on membership blocks role and membership edits while allowing foreign-key checks on the author. The shared `record_transition()` applies `Draft → Approved` and increments the version. The final text, status, `defect_status_history` event and request receipt commit together. The event records `previous_status`, `new_status`, `actor_id`, `changed_at` and `sequence_no`. Failure rolls back all changes.

## Integration and limits

- [SDA-10](SDA-10.md) supplies registration. [SDA-11](SDA-11.md) supplies uploads, private previews and draft editing. Approval checks recorded evidence. It does not fetch R2 objects again or verify that a person viewed each image. The checkbox is a UI confirmation.
- SDA-13 suggestions are optional. An engineer supplies the final text.
- SDA-14 owns initial assignment from an unassigned **Approved** defect to **Assigned**. SDA-12 stops at **Approved**. Both downstream migrations currently descend from the approval revision. Check Alembic heads when combining those branches.

## Migration and tests

Revision `e31c0a92b647` follows `ccf26b4df121`. It adds nullable `defects.category` with a nonblank check. Downgrade drops category data. Run the round trip only on a fresh disposable PostgreSQL instance.

Install the project dependencies as described in the README. Set `TEST_DATABASE_URL` to a dedicated local PostgreSQL database named `sitediary_test` and set a temporary `SESSION_SECRET`. The concurrency tests commit synthetic fixtures across independent connections. Keep production and shared development credentials out of this environment.

```powershell
cd backend
$env:DATABASE_URL = $env:TEST_DATABASE_URL
.\.venv\Scripts\python.exe -m alembic -x env=test upgrade head
.\.venv\Scripts\python.exe -m alembic -x env=test downgrade ccf26b4df121
.\.venv\Scripts\python.exe -m alembic -x env=test upgrade head
.\.venv\Scripts\python.exe -m alembic -x env=test current
.\.venv\Scripts\python.exe -m pytest -q
cd ../frontend
$env:NEXT_PUBLIC_API_URL = 'http://localhost:8000'
npm run lint
npm run build
npm run start
```

With Next.js on port 3000, run both browser regressions from the repository root in another terminal. They intercept API calls and use installed Edge by default.

```powershell
$tools = Join-Path $env:TEMP 'sda12-browser-tools'
npm install --prefix $tools --no-save playwright-core
$env:NODE_PATH = Join-Path $tools 'node_modules'
node --test tests/browser/sda-11-reload.cjs tests/browser/sda-12-approval.cjs
```

For a live check use a separate local preview database and isolated storage with synthetic data. Open a two-photo draft in review. Verify a blank description blocks approval. In a second tab change the area and add a third photo. Submit the first review, expect 409, then reload and verify exactly three previews and the new area. Confirm and approve. Refresh and compare the original bytes, status and history. The screenshots above used local test storage.
