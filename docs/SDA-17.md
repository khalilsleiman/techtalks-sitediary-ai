# SDA-17 | Engineer repair verification and rejection

An engineer opens the defect in the project register and compares the inspection evidence with the contractor's [repair submissions](SDA-16.md). Each attempt shows its photographs, notes, date and decision. Only the pending attempt on a **Repair submitted** defect offers review controls.

## Decisions

| Engineer action | Required input | New status | Contractor view |
| --- | --- | --- | --- |
| Reject repair | A reason of up to 2,000 characters, nonblank after trimming | Rejected | History shows the reason. The current contractor can submit a new numbered attempt. |
| Verify and close | No rejection reason | Closed | The defect is complete. No further submission is available. |

A decision is final for that attempt. Rejection keeps the original evidence and gives the contractor another opportunity to repair the defect. Verification closes the defect and retains all earlier attempts.

## Access and API

The engineer must have an active account and active engineer membership in the defect's active project. A submitter cannot review their own attempt, even after a role change. Contractors cannot decide repairs. The assigned contractor and authorized project engineers can read the attempts under the existing project visibility rules.

| Request | Purpose |
| --- | --- |
| `GET /defects/{id}/repair-submissions` | Read ordered attempts including notes, photo IDs, decisions and rejection reasons. |
| `GET /defects/{id}/repair-submissions/{sid}/photos/{pid}` | Read one private photograph for this defect and attempt. |
| `PUT /defects/{id}/repair-submissions/{sid}/review` | Decide a pending submission. Requires the authenticated session cookie, CSRF token and UUID idempotency key. |
| `GET /defects/{id}/history` | Read the ordered workflow, actor and attempt references. |

For example, reject the first attempt on version 4 with the following JSON body.

```json
{"decision":"Rejected","expected_version":4,"rejection_reason":"Seal the remaining gap at the left corner."}
```

After a contractor submits a new attempt, use its submission ID, a fresh key and the latest defect version. For example, verify the second attempt on version 6.

```json
{"decision":"Verified","expected_version":6}
```

A 200 response includes a `data` object with the defect and submission IDs, attempt number, decision, rejection reason, reviewer ID, review timestamp, resulting status and new version.

- Invalid sessions return 401. An invalid CSRF token, a visible contractor attempting review or self-review returns 403. Inaccessible defects and missing or mismatched submissions return 404.
- Invalid decisions or reasons return 422. Archived projects, stale versions, invalid transitions, already decided attempts and changed input under an existing key return 409.
- Retry an uncertain request with the same key and identical input. The receipt binds the actor, defect, submission, version, decision and normalized reason. A successful replay returns the stored result.
- After a conflict choose **Reload latest defect** and check the latest decision and evidence. Reloading does not send another decision. While a review is being saved the buttons are disabled.

## Audit and database

The service locks membership, project, defect and submission within the existing write transaction. The decision, reviewer, UTC review time and reason are saved on the attempt. The [audit service](SDA-18.md) records a single transition with the engineer, timestamp and submission ID and increments the defect version. History resolves the attempt number and shows the reason only on the rejection event. The request receipt commits with those changes.

No new migration is required. The single Alembic head remains `9b1e2c3d4f50` from SDA-16.

## Verification

Follow the [repository setup](../README.md) for Python 3.12 and a disposable PostgreSQL 17 database named `sitediary_test`. Set both database URLs to that database. From backend run the following commands.

```sh
python -m alembic heads
python -m alembic -x env=test upgrade head
python -m alembic -x env=test current
python -m alembic -x env=test check
python -m pytest -q tests/test_repair_review.py tests/test_e2e_lifecycle.py
python -m pytest -rs
```

From frontend set `NEXT_PUBLIC_API_URL=http://localhost:8000`, run `npm run lint`, `npx tsc --noEmit`, `npm run build` and serve with `npm run start`. With [Playwright Core and Edge](SDA-11.md#verification) available, run `node --test --test-concurrency=1 tests/browser/*.cjs` from the repository root.

| Local check | Result |
| --- | --- |
| Full backend suite | 333 passed, zero skipped. One Starlette TestClient warning concerns deprecated httpx support. |
| Review regressions | Concurrent engineer transactions produced one decision and one conflict. Identical retries returned the stored response. Changed payloads, invalid states, self-review, unrelated engineers, inactive membership and archived projects were rejected. |
| [Reference lifecycle](SDA-20.md) | The previously skipped scenario exercised two real uploads and both decisions, checked the old photograph, verified seven audit events and checked the closed PDF. |
| Alembic | One current head, no schema drift. The existing SQLAlchemy `dialect_options` warning also occurs on dev. |
| Build and quality | ESLint, TypeScript, production build, Ruff lint and formatting checks for changed Python files passed. |
| Browser | All 12 intercepted Edge tests passed, including retry, duplicate clicks and conflict recovery. A separate live run verified a stale engineer's 409 and reload, both attempts, four repair images, closure and a 390 px viewport without horizontal overflow. |

## Screenshots

The running production frontend used a local FastAPI server, synthetic users, PostgreSQL and in-memory test storage. The two attempts went through the submission and review endpoints.

[Rejection reason](screenshots/sda-17-rejection.png) · [Contractor resubmission](screenshots/sda-17-resubmission.png) · [Engineer verification](screenshots/sda-17-verification.png) · [Closed defect](screenshots/sda-17-closed.png) · [Mobile review](screenshots/sda-17-mobile.png)
