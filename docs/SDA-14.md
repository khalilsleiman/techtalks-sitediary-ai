# SDA-14 — Contractor assignment

Asaad implemented assignment and reassignment. This guide covers the workflow and regression checks for PR #9.

## Assign a defect

Sign in as an engineer on an active project. Expand an approved defect, select an active contractor from that project, choose a due date and submit **Assign contractor**. Check the defect status and the separate **Current assignment** section. Reload and expand the defect again to confirm the name, date and assignment time.

| Defect status | Engineer actions |
| --- | --- |
| Draft | Edit, request optional AI observations or review for approval |
| Approved | Assign a contractor |
| Assigned or Rejected | Reassign, retaining the current status |
| Repair submitted or Closed | No assignment or draft actions |

First assignment increments the version and records the Approved → Assigned transition. To hand over work, select the new contractor and date and submit **Reassign contractor**. The transaction closes the prior interval and opens the next at the same instant. It increments the version without adding a status event. The prior contractor loses access on subsequent requests. Other open sessions need a reload to reflect changes.

Contractors can read their own currently assigned defects and evidence. They cannot assign work. Project membership, role and active account checks are enforced by the API.

## API

Use the login session cookie. Writes require the session's `X-CSRF-Token` and a UUID `Idempotency-Key`. Retry an uncertain request with the same key and payload. Use a new key for a changed submission.

- `GET /projects/{project_id}/contractors` supplies active contractor options for project engineers.
- `POST /defects/{defect_id}/assignment` accepts the payload below. Use the current defect version and the selected contractor's user ID. The response supplies the authoritative status and version.
- `GET /projects/{project_id}/defects/{defect_id}/assignment` checks defect visibility and returns only `contractor_name`, `due_date` and `assigned_at` for the open interval. Responses use `Cache-Control: no-store`. The defect summary supplies the status.

```json
{
  "contractor_id": "a0c395a7-80fc-49ac-9dfd-a94465654936",
  "expected_version": 2,
  "due_date": "2030-05-21"
}
```

Dates use YYYY-MM-DD. Choose today in UTC or later. The form updates its minimum at UTC midnight and on focus. The due date stays a calendar date across time zones. Only the assignment timestamp converts to local time for display.

Sign in again on 401. Check permissions or CSRF on 403. A 404 can indicate a hidden defect or no current assignment. Reload and review a stale version on 409. Correct invalid input on 422.

## Regression fixes

Photos, approval, current details and assignment controls have distinct React keys per defect and version. This prevents stale draft controls and repeated evidence sections when status changes. The original evidence remains untouched. Eligible expanded defects share contractor options scoped to the project and session. Draft-only views never request the list.

## Verification

Use a disposable PostgreSQL 17 database with a test database name and the [repository test configuration](../README.md). From `backend`, run the following against an empty test database. The first upgrade reproduces the previous dev schema. Also run the direct upgrade to head on a second empty database. Revision `f4c2a9d17b30` adds assignment and repair submission storage. The current assignment read uses that schema unchanged.

```powershell
alembic -x env=test heads
alembic -x env=test upgrade af13c4db81e2
alembic -x env=test upgrade head
alembic -x env=test downgrade af13c4db81e2
alembic -x env=test upgrade head
alembic -x env=test current
alembic -x env=test check
python -m pytest
ruff check .
```

From `frontend`, run `npm ci`, `npm run lint`, `npm run build` and `npm run start`. Follow the [browser setup](SDA-11.md#verification) and run from the repository root in another terminal.

```powershell
node --test --test-concurrency=1 tests/browser/sda-11-reload.cjs tests/browser/sda-12-approval.cjs tests/browser/sda-13-suggestions.cjs tests/browser/sda-14-assignment.cjs
```

These tests intercept API calls. Separately, use the local API, synthetic accounts, private test storage and a mocked AI provider. Register one photo, review AI suggestions, approve, assign, refresh and reassign. Check one original after each action, both contractors' access before and after handover, and the browser console. Verify one photo key, three status events and two assignment intervals with exactly one open row.

## Local browser evidence

| Step | Expected result |
| --- | --- |
| [Approved](screenshots/sda-14-approved.png) | One photograph and no draft actions |
| [Assignment form](screenshots/sda-14-assignment.png) | Active contractor and valid date selected |
| [Assigned](screenshots/sda-14-assigned.png) | Current details separate from reassignment |
| [After refresh](screenshots/sda-14-assignment-refresh.png) | Same contractor and due date |
| [Reassigned](screenshots/sda-14-reassignment.png) | New contractor and date |
| [Contractor access](screenshots/sda-14-contractor-access.png) | The incoming contractor sees the assigned defect |
