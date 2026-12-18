# SDA-11 · Defect photographs

Engineers attach inspection evidence when registering a defect or editing a draft. **Registration requires at least one photograph.** This is the SDA-11 rule in the README, form, API and tests. The [SDA-10 guide](SDA-10.md) describes the earlier text-only registration contract. Existing drafts remain readable and editable and may receive their first photo later.

## Workflow

1. Open an active project as an engineer. Select **Register defect**, choose an active site area, and enter a description of 1–4,000 characters after trimming.
2. Select **Choose photographs**. Review the count and filenames. **Remove** takes a pending file out of this save. Select **Save Draft** to submit the complete batch.
3. Expand the reference to load saved photographs. Select an image for a full-resolution view in a new tab. Use **Retry preview** if an image cannot load.
4. Use **Edit Draft** to append photographs or correct the description or location. Existing evidence stays attached. Archived projects and defects that have left Draft are read-only for these operations.

[Upload](screenshots/sda-11-upload.png) · [Preview](screenshots/sda-11-preview.png) · [Edit Draft](screenshots/sda-11-edit-draft.png) · [Validation](screenshots/sda-11-validation.png) · [Conflict](screenshots/sda-11-reload-draft.png)

### Limits and preservation

Each save accepts up to **five** nonempty, still JPEG or PNG files of up to **10 MiB** and **24,000,000 pixels** each. The multipart request limit is 50 MiB plus 128 KiB for fields and framing. Each API process permits ten multipart attempts per user over 60 seconds.

The server checks the decoded format against any specific declared MIME type, verifies integrity and decodes the image before upload. It applies camera orientation and removes embedded metadata, including GPS. The retained inspection original is the full-resolution, sanitized image. JPEG is re-encoded at quality 95. Source bytes and EXIF are not retained. The application exposes no replacement or deletion operation for saved evidence.

## Configuration and migration

Follow the [README setup](../README.md) for Python 3.12, PostgreSQL 17 and the locked frontend dependencies. Configure the backend environment locally or through the deployment secret manager.

| Backend setting | Purpose |
| --- | --- |
| `DATABASE_URL`, `SESSION_SECRET` | Application database and session configuration |
| `FRONTEND_ORIGIN`, `COOKIE_SECURE` | Allowed browser origin and HTTPS cookie setting. Use `false` only for local HTTP. |
| `R2_ACCOUNT_ID`, `R2_BUCKET_NAME` | Cloudflare account and private evidence bucket |
| `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` | S3 API credentials for that bucket |

Use a dedicated nonproduction bucket for integration checks. Grant [Object Read & Write scoped to that bucket](https://developers.cloudflare.com/r2/get-started/s3/). Verify that both the [public development URL and custom domain access](https://developers.cloudflare.com/r2/buckets/public-buckets/) are disabled. Exclude inspection evidence from expiration rules. The backend uses boto3 with the account's HTTPS S3 endpoint, region `auto` and Signature V4. Bucket privacy and lifecycle settings must be verified in Cloudflare.

Set `NEXT_PUBLIC_API_URL=http://localhost:8000` in `frontend/.env.local` before starting or building locally. Keep all R2 settings on the backend. Restart the API after changing credentials.

From `backend`, run `.\.venv\Scripts\python.exe -m alembic upgrade head` before starting the API. Revision `ccf26b4df121` follows the [SDA-10 PR #6](https://github.com/khalilsleiman/techtalks-sitediary-ai/pull/6) history revision `b2a4d6c8e0f1`. It adds the `photos` table and defect/submission index. Each row has a UUID, defect and uploader foreign keys, timestamp, validated media type and unique storage key. Inspection rows require `submission_id IS NULL`. Downgrading drops photo metadata and leaves bucket objects in place. Test downgrades only in disposable environments.

## Access and API

Sign in via `POST /auth/login` and retain the HttpOnly session cookie. Obtain `X-CSRF-Token` from the login response or `GET /auth/me`. Writes require that token, an active engineer membership, an active project and a fresh UUID `X-Request-ID`. The API checks project membership and the defect/photo relationship before opening storage. Engineers can view their project's saved evidence after approval or archival. The existing contractor read path requires a current assignment and the separately deployed assignment table.

| Method and path | Contract |
| --- | --- |
| `POST /projects/{project_id}/defects` | Multipart `area_id`, `description` and one or more `photos` parts. Returns 201 and a version 1 draft. |
| `GET /projects/{project_id}/defects` | Lists visible defects. |
| `GET /projects/{project_id}/defects/{defect_id}` | Returns current fields, status and version. |
| `PATCH /projects/{project_id}/defects/{defect_id}` | Supply `expected_version` and at least one change. Use multipart to append photos or JSON for description and/or area. Returns 200 with the new version. |
| `GET /projects/{project_id}/defects/{defect_id}/photos` | Lists photo IDs, parent ID, media type, uploader and timestamp. Storage keys stay private. |
| `GET /defects/{defect_id}/photos/{photo_id}` | Streams the authorized image with private, no-store and nosniff headers. |
| `GET /projects/{project_id}/defects/{defect_id}/photos/{photo_id}` | Equivalent stream with explicit project scope. |

### Example with HTTPX

Run in the backend virtual environment against an isolated local setup. Replace the project and area IDs with values from `GET /projects` and `GET /projects/{project_id}/areas`. Supply two synthetic image files in the working directory.

```python
from getpass import getpass
from uuid import uuid4

import httpx

project = "8cb19c10-d849-482a-8e97-d449a8ba9137"
area = "2d221bb6-6136-47ea-b9cc-a898250876dc"
register = f"/projects/{project}/defects"

with httpx.Client(base_url="http://localhost:8000", timeout=60) as client:
    login = client.post("/auth/login", json={
        "email": input("Engineer email: "), "password": getpass(),
    })
    login.raise_for_status()
    headers = {"X-CSRF-Token": login.headers["X-CSRF-Token"],
               "X-Request-ID": str(uuid4())}
    with open("wall.jpg", "rb") as wall:
        draft = client.post(register, headers=headers,
            data={"area_id": area, "description": "Crack above the landing"},
            files=[("photos", ("wall.jpg", wall, "image/jpeg"))])
    draft.raise_for_status()
    record = f"{register}/{draft.json()['id']}"
    headers["X-Request-ID"] = str(uuid4())
    with open("joint.png", "rb") as joint:
        edit = client.patch(record, headers=headers,
            data={"expected_version": str(draft.json()["version"])},
            files=[("photos", ("joint.png", joint, "image/png"))])
    edit.raise_for_status()
    photos = client.get(f"{record}/photos").raise_for_status().json()
    image = client.get(f"{record}/photos/{photos[0]['id']}").raise_for_status()
    print(edit.json()["version"], len(photos), image.headers["content-type"])
```

## Conflicts, retries and failures

A draft update locks and refreshes the defect before checking status and version. An outdated write returns 409 before uploading files. The editor disables saving and keeps the unsaved text available to copy. **Reload latest draft** replaces the description and location, refreshes site area choices, and loads the current version. Expanded evidence refreshes with that version. Pending files remain selected if the record is still a draft. Review them and reapply any needed edits before saving. Cancel discards pending changes.

For an interrupted save, retry with the same request ID, fields and files in the same order. The receipt returns the previous successful response without uploading again. Changing input under the same ID returns 409. A new ID represents a new operation.

| Response | Action |
| --- | --- |
| 401 / 403 / 404 | Check login, CSRF token, membership and the project, defect and photo IDs. |
| 409 | Resolve a stale version, changed status, archived project or request ID conflict. |
| 413 / 415 / 422 | Reduce size or count, use a still JPEG or PNG, replace damaged images or correct the form. |
| 429 | Wait for the retry interval before uploading again. |
| 503 | Check storage configuration or availability and retry the unchanged save. |

PostgreSQL commits the defect, photo rows, creation history where applicable and request receipt together. Keys use server-generated IDs under `projects/{project_id}/defects/{defect_id}/original/`. Upload and flush failures or a rejected integrity constraint trigger best-effort deletion of the attempted batch. A lost commit acknowledgement can mean the database already committed. In that case the application preserves the objects. After an interruption or failed cleanup, reconcile old keys against committed rows and active uploads before deleting anything.

For future PDF reporting, authorize the defect first, select its inspection rows and read each key with `get_photo_storage().open(key)`. Close the stream after reading.

## Verification

Use an empty, dedicated PostgreSQL database named `sitediary_test` and a fresh shell. Set `TEST_DATABASE_URL` to that database and supply a test-only `SESSION_SECRET`. The photo tests substitute an in-memory bucket. No R2 credentials are needed.

```powershell
cd backend
$env:DATABASE_URL = $env:TEST_DATABASE_URL
.\.venv\Scripts\python.exe -m alembic -x env=test upgrade head
.\.venv\Scripts\python.exe -m alembic -x env=test current
.\.venv\Scripts\python.exe -m pytest -q
cd ../frontend
npm run lint
npm run build
npm run start
```

For the optional browser regression, build with the local API URL above and start Next.js on port 3000. In another terminal run the following from the repository root. The test intercepts API calls and uses installed Edge. Set `BROWSER_CHANNEL=chrome` to use installed Chrome.

```powershell
$tools = Join-Path $env:TEMP 'sda11-browser-tools'
npm install --prefix $tools --no-save playwright-core
$env:NODE_PATH = Join-Path $tools 'node_modules'
node --test tests/browser/sda-11-reload.cjs
```

For an end-to-end check, run the real API with isolated storage and synthetic data. Register two images, verify an unauthenticated preview is denied, and edit the same draft in two tabs. In one tab move it to a newly created area and append a photo. In the other, verify a stale save is blocked, reload, confirm the new area and photographs, then save a pending photo and refresh. Confirm all four photographs remain accessible to the engineer.
