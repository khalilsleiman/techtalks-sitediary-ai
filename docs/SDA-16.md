# SDA-16 | Repair submissions

Open **My assignments**, select the assigned defect, add after-repair photographs and choose **Submit repair**. A successful submission appears as **Ready for Inspection** on the contractor dashboard. Engineers expand the defect in the project register to see the attempts in order.

## Acceptance and access

- Only the current contractor with active project membership may submit. The project must be active. A handover removes the previous contractor's assignment access. Engineers can inspect evidence but cannot submit as the contractor.
- Both **Assigned** and **Rejected** transition to **Repair submitted**. Every new submission adds a numbered attempt to that defect and retains earlier notes and photographs. A pending attempt blocks new ones.
- Each attempt links to its assignment. The shared workflow increments the version and records one [history event](SDA-18.md) with the contractor, timestamp and submission UUID. The attempt, photo records, event and request receipt commit together.
- Project engineers and the current contractor can read attempts and photographs under the existing visibility rules. An archived project stays readable but cannot accept new evidence. Missing or inaccessible records return 404. Invalid sessions return 401.
- Upload one to five still JPEG or PNG images, each nonempty, at most 10 MiB and 24 megapixels. The shared [photo pipeline](SDA-11.md) validates and re-encodes each file before private storage. Notes are optional, up to 4,000 characters. Blank notes become null. Invalid formats return 415, oversized batches or images 413 and invalid fields 422.
- Repair photos have a separate submission link. A photo request must match the defect, attempt and photo IDs together. Responses prevent caching. On upload failure the transaction rolls back and storage cleanup attempts to remove only objects from this submission. An uncertain commit leaves objects intact to protect potentially committed evidence.

## API example

Use a local authenticated session and the CSRF token from login or `GET /auth/me`. Set `DEFECT` to the defect UUID and `KEY` to a new UUID. Read `version` from the authorized assignment detail and set `VERSION` to that value.

```sh
API=http://localhost:8000
curl -b cookies.txt "$API/me/assigned-defects/$DEFECT"

REPAIRS="$API/defects/$DEFECT/repair-submissions"
curl -b cookies.txt -H "X-CSRF-Token: $CSRF" -H "Idempotency-Key: $KEY" \
  -F "expected_version=$VERSION" -F "notes=Sealed the joint" \
  -F "photos=@joint.png" -F "photos=@sill.jpg" "$REPAIRS"

curl -b cookies.txt "$REPAIRS"
curl -b cookies.txt "$REPAIRS/$SUBMISSION/photos/$PHOTO" -o joint.png
```

The multipart POST returns 201 with `data.submission_id`, `defect_id`, `attempt_no`, `notes`, `photo_ids`, `status` and `version`. Use the returned submission and photo UUIDs for the last GET. The list GET also includes submission and review timestamps and the review decision.

## Recovery and retries

The form keeps files and notes in memory. A full page reload or navigation away discards them. Returning to the tab hides the form and disables submission until the assignment is checked. The authorized detail response supplies the current contractor, assignment, defect and version together. A temporary load failure offers **Retry**. Loss of access, a changed assignment or a status that no longer permits submission clears the form.

After a network failure, retry unchanged input with the same key. The receipt is scoped to the actor and covers the operation, defect, version, normalized notes and ordered input image hashes. Changing the version, notes or selection starts a new request. A mismatched receipt or stale version returns 409. Choose **Reload latest defect**, review the current record and submit explicitly if still eligible. Recovery never submits automatically.

## Database and SDA-17 integration

Apply `9b1e2c3d4f50` after the dev head `f13c28d93e92`. It adds nullable text and a length constraint to `repair_submissions.notes`. Existing attempts have null notes. Downgrading removes the constraint and column, losing note text. Back up notes before any rollback that must preserve them.

SDA-17 owns the engineer decision on a pending attempt. Use the existing submission ID for review and history. A rejection should retain the reason and previous evidence. The next submission gets a new ID and attempt number. Verification and rejection endpoints are outside this PR.

## Verification

Follow the [repository setup](../README.md) with Python 3.12 and an isolated PostgreSQL 17 cluster. Point both database URLs at its disposable `sitediary_test` database. From backend run the following commands.

```sh
python -m alembic heads
python -m alembic -x env=test upgrade head
python -m alembic current
python -m alembic -x env=test check
python -m pytest -rs
python -m ruff check .
```

From frontend run `npm ci`, `npm run lint`, `npx tsc --noEmit`, `npm run build` and `npm run start` with the API origin set to http://localhost:8000. With [Playwright Core and Edge](SDA-11.md#verification) available, run `node --test --test-concurrency=1 tests/browser/*.cjs` from the repository root.

| Check | Local result |
| --- | --- |
| Backend | 314 passed, including 17 repair tests. Concurrent identical retries returned the same attempt. Different keys produced one success and one conflict. Both races produced one upload and one submission event. |
| Baseline exceptions | One skipped full lifecycle test needs SDA-17 routes. Starlette TestClient warns about deprecated httpx support. Ruff lint passed. Changed Python files passed formatting. Four unrelated files still need formatting. |
| Migration | One head at `9b1e2c3d4f50`. Clean upgrade and populated downgrade plus re-upgrade passed. Three attempts and five photo links survived. Alembic detected no drift. The SQLAlchemy `dialect_options` warning also reproduced on dev. |
| Frontend | Clean install, lint, TypeScript and production build passed. npm warned that ESLint 9.39.5 is deprecated. |
| Browser | 11 intercepted Edge checks passed. The regression dispatches `visibilitychange` because switching headless tabs did not emit it. A separate live run used Next.js, FastAPI, PostgreSQL and in-memory storage to verify multiple images, notes, status, engineer previews, mobile width and attempt 2 after a seeded rejection. No live R2 bucket was used. |

## Screenshots

Captured from the running app with synthetic records and test images.

[Contractor form](screenshots/sda-16-form.png) · [Two photos and notes](screenshots/sda-16-selected.png) · [Success](screenshots/sda-16-success.png) · [Engineer evidence](screenshots/sda-16-engineer.png) · [Rejected assignment](screenshots/sda-16-resubmission.png) · [Mobile](screenshots/sda-16-mobile.png)
