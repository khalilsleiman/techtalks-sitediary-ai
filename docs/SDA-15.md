# SDA-15 | My assignments

Asaad Nassar implemented the contractor dashboard, assignment queries, detail pages, navigation and original tests. Hadi Faraj integrated the shared audit history and project filters, resolved the router conflict and extended verification in PR #13.

## Find work

Sign in and choose **My assignments** in the workspace navigation. On a phone, open the navigation menu first. The list shows the reference, description, project, site area, due date, status and next action. Open a reference or tap a card to see the complete description, category, assignment time, inspection photographs and chronological history.

Choose a project to narrow the list and its counts. The project options come from the signed-in user's assignments. Filters operate on the loaded list without additional API requests. An empty dashboard means there are no current assignments. An empty filtered view means no records match those choices.

| View | Included work |
| --- | --- |
| All | Current assignments across the selected projects |
| Needs action | Assigned defects needing repair and rejected attempts needing resubmission |
| Waiting review | Repair submitted, displayed as Ready for Inspection |
| Closed | Verified defects with a current assignment |

Actionable records appear first, followed by other records. Within each group the earliest due date comes first, then reference code. Archived projects remain readable under existing membership rules and show no repair prompt. Refresh to get the latest assignments. Returning from another browser tab also reloads the data.

## API and access

- `GET /me/assigned-defects` returns an array. Optional `project_id` (UUID) and `status` (workflow value) filters can be combined. A valid unmatched project returns an empty array. Malformed UUIDs and unknown statuses return 422.
- `GET /me/assigned-defects/{defect_id}` includes the same fields and a history array ordered by sequence. The shared SDA-18 query supplies actor names, timestamps, previous and new status, submission UUIDs, attempt numbers and the reason for a rejection. The detail page uses that response directly.
- Both endpoints require a valid session and active account. The API returns 401 for invalid sessions. Only active, non-removed contractor memberships with a current assignment qualify. Engineer roles in other projects confer no dashboard access there. Missing or inaccessible details return 404. Responses use no-store.
- Inspection evidence uses the existing private project photo listing and authenticated preview routes. A handover ends the previous assignment. Subsequent requests from the former contractor lose access to the record, photos and history unless independently authorized. Membership removal or a role change also removes dashboard access. Reassignment and membership events do not add lifecycle events.
- Contractor access excludes approval, assignment, membership management and PDF export. SDA-16 should recheck current assignment and project writability before accepting evidence. SDA-17 must reserve verification, rejection and closure for authorized engineers. See [SDA-18](SDA-18.md) for attempt identifiers and reasons.

## Verification

Use Python 3.12 and the development requirements. Configure a disposable PostgreSQL 17 database named `sitediary_test` and set both database URLs and the session secret. From backend run the following commands.

```sh
python -m alembic -x env=test upgrade head
python -m pytest -q tests/test_contractor_dashboard.py tests/test_dashboard_rules.py
python -m pytest -q
```

SDA-15 requires no schema changes. The integration uses the dev head `f13c28d93e92`.

For the intercepted browser regression, build the frontend with `NEXT_PUBLIC_API_URL=http://localhost:8000` and serve it at localhost port 3000. With playwright-core and Edge available, run `node --test tests/browser/sda-15-dashboard.cjs` from the repository root. The regression exercises retry, combined filters, keyboard navigation, mobile width, history and revocation.

For live verification use an isolated API, disposable storage and two contractor accounts. Add both to the project as an engineer. Register and approve a defect with photographs, assign it to A and confirm B has no access. Reassign to B, refresh both sessions and verify private evidence and history change hands. Check that the engineer can download the report and contractors cannot. The rejected example below uses seeded downstream data. Repair submission and review routes remain pending.

## Screenshots

[Desktop](screenshots/sda-15-dashboard.png) · [Mobile](screenshots/sda-15-mobile.png) · [Details](screenshots/sda-15-details.png) · [Filters](screenshots/sda-15-filters.png) · [Empty dashboard](screenshots/sda-15-empty.png) · [History](screenshots/sda-15-history.png)
