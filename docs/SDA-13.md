# SDA-13 — Optional AI defect observations

An active project engineer can ask for a description based on **one selected original photograph and the saved draft description**. The engineer decides what to save. Registration, manual editing and approval work without OpenAI.

## Review a suggestion

1. Expand a saved **Draft** in an active project's defect register. Check the description and the original photographs. Save any manual edits first.
2. Open **AI observations (optional)** and choose a numbered photograph. Check that the text and visible image content can be shared with OpenAI. Select **Generate observations** once.
3. Compare the observations with site evidence. The suggested category is advisory. Correct the proposed description, including unsupported measurements or conclusions.
4. Choose an action.

| Action | Effect on the defect |
| --- | --- |
| Generate | Leaves the saved description, status, version and status history unchanged. |
| Discard suggestion | Records a rejection separately and leaves the defect unchanged. |
| Accept and save draft text | Saves only the reviewed description, advances the version once and leaves the defect in Draft. |
| Edit Draft | Opens the ordinary editor. Copy any unsaved suggestion text you need before leaving the review. |
| Review for approval | Starts the separate [SDA-12 approval workflow](SDA-12.md). |

AI can misinterpret a photograph. Check observations on site. Never rely on generated wording for structural safety, a diagnosis or a repair decision.

[Generated observations](screenshots/sda-13-ai-observations.png) · [Edited proposal](screenshots/sda-13-edit-suggestion.png) · [Accepted draft](screenshots/sda-13-accepted.png) · [Manual fallback](screenshots/sda-13-manual-fallback.png)

These captures use a local mock provider, synthetic inspection images and a test photo store.

## Configuration and privacy

Follow the README for the backend, PostgreSQL, sessions and frontend. Apply `python -m alembic upgrade head` from `backend`. Restart the backend after changing configuration.

| Backend setting | Use |
| --- | --- |
| `OPENAI_API_KEY` | Leave unset for manual operation. A live request needs an authorized backend key and may incur charges. |
| `OPENAI_MODEL` | Defaults to the project's approved `gpt-4.1-mini`. |
| `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET_NAME` | Private inspection storage from [SDA-11](SDA-11.md). |

Keep credentials out of source control, browser code, screenshots and logs. Avoid verbose SDK or HTTP payload logging. The frontend needs the API address in `NEXT_PUBLIC_API_URL`.

The backend checks the project, active engineer membership, defect, version and photo ownership. Only original JPEG or PNG evidence for that defect qualifies. It reads the private object, validates and re-encodes a copy, removing metadata such as EXIF/GPS and PNG comments. The stored original stays intact. The provider receives image data and the saved description. The application omits bucket URLs, storage keys and project identifiers. **Visible faces, labels and sensitive information in the description remain visible.** Skip generation if that material cannot be shared.

The Chat Completions request sets `store=false`, a 20-second SDK timeout, zero automatic retries, JSON object mode and a 900-token completion limit. Storage and network time can add to the elapsed time. A complete, non-refused response must match the three expected fields. Observations and proposed wording must be nonblank. The suggested category may be null. The browser renders the output as plain text.

## API examples

Sign in through `POST /auth/login` and retain the session cookie. Use the `X-CSRF-Token` response header from login or `GET /auth/me` for both writes. Replace the placeholders with UUIDs from the authenticated project. Use `GET /projects/{project_id}/defects/{defect_id}` for the version and `GET /projects/{project_id}/defects/{defect_id}/photos` for original photo IDs.

Generation explicitly sends data to the configured provider. Use a mock for tests.

```http
POST /projects/{project_id}/defects/{defect_id}/suggestions
Content-Type: application/json
X-CSRF-Token: <current CSRF token>
X-Request-ID: 7b1bd8f4-4f34-4f91-9194-cc9d446c5003

{"photo_id":"6fed78f3-a399-4d25-98be-1931d956dd7b","expected_version":1}
```

An example HTTP 200 response follows.

```json
{
  "id": "eee076b6-3447-4b25-a732-48295a013827",
  "observations": "A narrow line crosses the horizontal joint.",
  "suggested_category": "Concrete finish",
  "draft_description": "A diagonal line is visible above the landing."
}
```

Only the requesting engineer can review the suggestion. To accept, send the exact reviewed wording. It must contain 1–4,000 characters after trimming.

```http
PATCH /projects/{project_id}/defects/{defect_id}/suggestions/{suggestion_id}
Content-Type: application/json
X-CSRF-Token: <current CSRF token>

{"decision":"accepted","description":"Verified a diagonal crack across the joint above the east landing."}
```

To discard instead, send `{"decision":"rejected"}` to the same PATCH endpoint. Both decisions return the current defect on success. The API rejects extra fields such as `status`. Replaying an identical decision while the defect is still a draft does not increment its version again.

## Failures, retries and manual fallback

- **401, 403 or 404** — Check sign-in, CSRF, project access and photo ownership. Contractors cannot generate or review suggestions.
- **409** — A request is in progress, the request ID has conflicting input, the suggestion was reviewed, the project is archived or the reviewed draft changed. Copy edits before choosing **Reload latest defect**. Check the current location, version and evidence before generating again.
- **422** — Correct the request ID, photo ID, positive integer version or decision body.
- **429** — Wait for `Retry-After`. Each API process allows five new generations per engineer per 60 seconds. Multiple workers have separate counters.
- **503** — Missing configuration, unreadable evidence, provider failure, timeout or invalid output. Use **Edit Draft** to continue manually. No AI response is required for approval.

For a lost response, repeat the same POST with the same UUID and payload. A ready result is replayed after access and version checks. A failed request returns 503 again. A fresh attempt needs a new UUID. A pending request blocks another ID for the same engineer, photo and draft version for two minutes, allowing recovery if a worker exits. A reviewed or pending ID cannot start another generation.

The backend commits a pending request before network I/O and rechecks account, membership, project status and draft version before publishing the result. A failed recheck prevents the generated text from becoming available. The UI keeps unsaved edits if reloading fails. Closing a review does not implicitly reject the stored suggestion.

## Migration and dependencies

Revision `af13c4db81e2` follows SDA-12 revision `e31c0a92b647`. It creates `ai_suggestions` with a unique requester/request ID pair, a defect/photo foreign key, the source version, proposed and accepted wording and decision state. Rejection preserves the suggestion row. Downgrade drops this table and its data. No AI operation writes a status transition.

The feature uses [SDA-10 registration](SDA-10.md), [SDA-11 private photographs](SDA-11.md) and [SDA-12 approval](SDA-12.md). Assignment remains separate. Check Alembic heads when integrating sibling migrations.

## Reproduce the checks

Install the README dependencies. Set `TEST_DATABASE_URL` to a **disposable local PostgreSQL database named sitediary_test** and use a temporary `SESSION_SECRET`. Never run the downgrade against shared data. Leave live AI and storage credentials unset. The suggestion tests use an in-memory bucket and mock HTTP transport for the OpenAI SDK.

```powershell
cd backend
$env:DATABASE_URL = $env:TEST_DATABASE_URL
.\.venv\Scripts\python.exe -m alembic -x env=test upgrade head
.\.venv\Scripts\python.exe -m alembic -x env=test downgrade e31c0a92b647
.\.venv\Scripts\python.exe -m alembic -x env=test upgrade head
.\.venv\Scripts\python.exe -m alembic -x env=test current
.\.venv\Scripts\python.exe -m pytest -q
cd ../frontend
$env:NEXT_PUBLIC_API_URL = 'http://localhost:8000'
npm run lint
npm run build
npm run start
```

With the production build running on port 3000, use another terminal at the repository root. These browser tests intercept API traffic and use installed Edge by default.

```powershell
$tools = Join-Path $env:TEMP 'sda13-browser-tools'
npm install --prefix $tools --no-save playwright-core
$env:NODE_PATH = Join-Path $tools 'node_modules'
node --test tests/browser/sda-11-reload.cjs tests/browser/sda-12-approval.cjs tests/browser/sda-13-suggestions.cjs
```

For a full workflow check, run a separate preview database, local bucket and mock AI transport. Register two synthetic images, select the second, generate and discard. Generate again, edit and accept. Refresh and verify Draft with version 2 and unchanged evidence. Simulate an outage, save manually and approve. Check that history contains only creation and manual approval.
