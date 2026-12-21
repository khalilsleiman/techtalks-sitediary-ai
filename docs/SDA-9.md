# SDA-9 · Project membership and role-based access control

[Story SDA-9](https://khalilsleiman130.atlassian.net/browse/SDA-9) controls access through an enabled account and the current membership of one project. The same person can be an engineer on one site and a contractor on another. Sign in using the [local setup](../README.md) and open **Projects**.

## Manage a team

1. Open a project as an engineer. Select **View members** to see names, project roles and membership status. **Refresh list** discards the pending form and reloads current permissions.
2. Select **Add member**, enter the exact email of an existing enabled account, choose a role and confirm. The default is Contractor. The same form restores a deactivated membership. No invitation is sent.
3. Use **Change role** to review and confirm the new permissions. A project engineer can grant the same authority to another member. The project creation flag is managed separately and is never writable through this API.
4. Reassign any open defects before changing a contractor's role or selecting **Deactivate**. Confirm the action to withdraw access. Historical membership, evidence and audit references stay in place.
5. Reload after a conflict. Another engineer may have changed the role or archived the project. Server authorization takes effect on the next request, including in already signed-in sessions. Open tabs may display previously loaded content until a refresh or denied operation.

[Member list](screenshots/sda-9-members.png) · [Add member](screenshots/sda-9-add-member.png) · [Change role](screenshots/sda-9-change-role.png) · [Contractor view](screenshots/sda-9-contractor-view.png) · [Access revoked](screenshots/sda-9-access-denied.png)

## Permission matrix

All engineer and contractor columns assume an enabled account, `active = true` and `removed_at IS NULL` on this project. Assigned and unassigned refer to the contractor's relationship to the **specific defect**. Archived projects allow authorized reads only. Workflow state, evidence requirements and version checks still apply.

| Operation | Visitor | Engineer | Contractor, any | Assigned | Unassigned | Inactive | Removed | Non-member |
|---|---|---|---|---|---|---|---|---|
| View project and site areas | No | Yes | Yes | Yes | Yes | No | No | No |
| List and manage members | No | Yes | No | No | No | No | No | No |
| Manage site areas | No | Yes | No | No | No | No | No | No |
| Register defect | No | Yes | No | No | No | No | No | No |
| Edit draft | No | Yes | No | No | No | No | No | No |
| View defect | No | Yes | Scoped | Yes | No | No | No | No |
| View inspection photographs | No | Yes | Scoped | Yes | No | No | No | No |
| Upload inspection photographs | No | Yes | No | No | No | No | No | No |
| Approve defect | No | Yes | No | No | No | No | No | No |
| Request AI suggestions | No | Yes | No | No | No | No | No | No |
| Review AI suggestions | No | Yes | No | No | No | No | No | No |
| View current assignment | No | Yes | Scoped | Yes | No | No | No | No |
| List contractors, assign or reassign (SDA-14) | No | Yes | No | No | No | No | No | No |
| Submit repair evidence (SDA-16) | No | No | Scoped | Pending | No | No | No | No |
| Verify repair (SDA-17) | No | Pending | No | No | No | No | No | No |
| Reject repair (SDA-17) | No | Pending | No | No | No | No | No | No |
| Close defect (SDA-17) | No | Pending | No | No | No | No | No | No |
| Generate PDF (SDA-19) | No | Pending | No | No | No | No | No | No |

**Scoped** requires a current assignment. **Pending** describes an intended permission for another story. PDF access is conservatively restricted to engineers pending a policy decision. No global administrator role is introduced.

As a governance safeguard, engineers cannot edit or deactivate their own membership. Another active engineer must perform the change. This keeps at least one active engineer during membership operations. Global account disabling is outside this API. Administrative recovery for a project with no enabled engineer requires a separate policy.

## API

Use the HttpOnly `sitediary_session` cookie from `POST /auth/login`. Recover `X-CSRF-Token` from the login or `GET /auth/me` response headers. Send that header and a new UUID `X-Request-ID` on each membership POST and PATCH. Identical retries use the original ID. Always reload current state after a retry since receipts contain the original response. Routes return `Cache-Control: no-store`.

| Route | Success | Behavior |
|---|---|---|
| `GET /projects/{project_id}/members` | 200 | Array of membership views, including inactive memberships |
| `POST /projects/{project_id}/members` | 201 | Add or reactivate an existing user by exact email |
| `PATCH /projects/{project_id}/members/{user_id}` | 200 | Change the role or deactivate using the current membership version |

Example POST body

```json
{"email":"crew@example.com","role":"contractor"}
```

Example response

```json
{"user_id":"89e4f268-45c6-4626-9009-7a66d6a33a62","full_name":"Demo Contractor","role":"contractor","active":true,"version":1}
```

To promote this member, PATCH with `{"role":"engineer","expected_version":1}`. After a successful promotion, PATCH with `{"active":false,"expected_version":2}` to deactivate. The response has the same fields with an incremented version. The two operations are mutually exclusive. No account directory, emails, password data or global permissions are returned.

| Status | Meaning |
|---|---|
| 401 | Sign in again. Session or account is invalid. |
| 403 | Check CSRF and project role. Contractor defect reads also fail closed without assignment data. |
| 404 | Project or record is outside the caller's scope, or no eligible target exists. Private photo routes hide inaccessible records. |
| 409 | Duplicate, self-change, archived project, stale version, request ID conflict, simultaneous change, open assignment or unverifiable assignment state. |
| 422 | Invalid email, role, UUID, version, unsupported field or malformed operation. |

## Contractor assignments

Use [SDA-14](SDA-14.md) to assign an Approved defect or reassign an Assigned or Rejected defect. Only active contractors in the same project are eligible. The form reloads eligible choices after member edits and a member list refresh. A current assignment survives a page reload. The outgoing contractor loses access to the defect, its assignment and private photos on the next request.

Assignment writes use the same session and CSRF validation with a UUID `Idempotency-Key`. For example, POST to `/defects/{defect_id}/assignment` with the current defect version and a due date of today in UTC or later.

```json
{"contractor_id":"89e4f268-45c6-4626-9009-7a66d6a33a62","expected_version":2,"due_date":"2030-05-21"}
```

Both write paths lock the actor membership and project before inspecting assignments. A contractor role change or deactivation returns 409 while any current assignment in that project points to a defect other than Closed. Finish the review of any submitted repair before attempting a handover. Ended intervals and closed defects do not block membership changes. A missing assignment table blocks contractor removal regardless of schema version.

[Project members](screenshots/sda-9-team.png) · [Blocked deactivation](screenshots/sda-9-removal-blocked.png) · [Blocked role change](screenshots/sda-9-role-blocked.png) · [Reassigned after refresh](screenshots/sda-9-handover.png) · [Incoming contractor](screenshots/sda-9-assignee.png) · [Successful deactivation](screenshots/sda-9-removed.png)

## Database and audit

Merge revision `900aa94a02f8` joins `d914ec327a50` and `f4c2a9d17b30` without changing historical revisions. From an empty database or either parent, check the database URL and run `python -m alembic upgrade head` from backend. Verify `current`, `heads` and `check`. Upgrade before starting the integrated API.

Revision `d914ec327a50` follows `af13c4db81e2`. It keeps the existing `(project_id, user_id)` primary key, role constraint and foreign keys. Existing memberships start at version 1. Earlier activity is not reconstructed. `membership_events` records additions (including a new project's first engineer), role changes, deactivations and restorations. Each row contains the project, subject, version, actor, timestamp, action, old role and resulting role. Composite references preserve both participants in that project.

Membership changes lock the actor membership and active project before reserving the receipt. A busy target row returns a retryable conflict. The version prevents overwrites from stale forms. A failed event insert rolls back the membership and request receipt. Session activity follows the separate authentication transaction. Deactivation sets `active=false` and records `removed_at`. Re-adding clears that timestamp and retains the previous event.

The application only appends membership events. Database-level immutability remains part of SDA-18. Downgrading removes these events and the version column. Test downgrades only on disposable data.

## Integration

- **Asaad, SDA-14 and SDA-15** — Use active project membership, `require_project_contractor` and the project, contractor and defect IDs with `ended_at IS NULL`. Keep the contractor membership locked while assigning. The SDA-9 guard blocks changes for open assignments. Synchronize PR #13 with the integrated base and retest dashboard access after handover and removal.
- **SDA-16** — Use `get_current_user_for_write`, `require_current_assignment(..., for_update=True)` in `app.services.defect_visibility`, an active project check and the permitted workflow transition before persisting repair evidence. Check project and defect access on downloads too.
- **SDA-17** — Require `get_current_user_for_write`, locked `require_project_engineer` and `require_active_project`, then lock the project-scoped defect and validate the submission and workflow transition. Contractors cannot approve, verify, reject or close defects.
- **Karim, SDA-18 through SDA-20** — Keep membership events separate from defect status history. Enforce append-only access and retain actor references. Authorize the defect and evidence before PDF rendering. Exercise revocation and contractor reassignment with independent authenticated sessions during lifecycle testing.

## Verification

Follow [README sections 5–9](../README.md) for local setup. From `backend` use a dedicated isolated PostgreSQL 17 instance with an empty `sitediary_test` database, test-only secret and both connection URLs set to that database in the test shell.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m alembic -x env=test upgrade head
& $py -m alembic -x env=test downgrade af13c4db81e2
& $py -m alembic -x env=test upgrade head
& $py -m alembic -x env=test current
& $py -m alembic -x env=test check
& $py -m pytest -q tests/test_project_members.py
& $py -m pytest -q
& $py -m ruff check .
& $py -m ruff format --check .
```

The tests use real assignment tables and independent sessions for competing membership and assignment writes. Run the [browser setup](SDA-11.md#verification) with the production build and `node --test tests/browser/sda-9-members.cjs` from the root. This mobile regression intercepts API calls. For full verification use an engineer and two synthetic contractor accounts, a separate isolated application database and private test storage. Add a contractor, check a denied write, promote and demote using the same sessions, deactivate, then reload the contractor's project URL. Confirm loss of access and retention of earlier evidence.

## Integrated verification

With dev at `82af84f`, 198 backend tests passed without failures or skips. PostgreSQL 17 passed fresh installation, upgrades from both populated parents, disposable downgrade and re-upgrade and schema checks. The two upgrade paths retained two assignment intervals and seven membership events respectively, along with the shared defect and photo records. The concurrency test uses independent engineers and verifies that assignment and deactivation cannot both succeed.

ESLint, production build and seven sequential browser tests covering SDA-9 and SDA-11 through SDA-14 passed. The separate local browser run used synthetic accounts and isolated storage. It approved without AI, blocked deactivation and promotion, then handed over the defect and verified private evidence access in existing sessions. Restoration and role changes refreshed the contractor selector. One original photo remained after reload. The database recorded three defect events separately from membership changes. Repair submission, verification and the complete seven-event workflow remain downstream checks.
