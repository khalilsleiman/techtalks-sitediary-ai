# SDA-18 | Defect history

Karim Kanaan implemented the audit service, workflow and endpoints. Hadi Faraj integrated RBAC, the timeline and repair reporting in PR #5.

Expand a defect on the project page. The timeline loads on expansion and reloads when the defect version changes. It displays local time. Retry repeats the read if it fails.

[Desktop timeline](screenshots/sda-18-history.png) · [Mobile timeline](screenshots/sda-18-history-mobile.png)

## Read contract

`GET /defects/{id}/history` returns an uncached JSON array sorted by unique per-defect `sequence_no`. Each row includes `previous_status`, `new_status`, `actor_id`, `actor_name`, `changed_at`, `submission_id`, `attempt_no` and `rejection_reason`. Creation starts at sequence 1 with no previous status. Only the rejection event displays a reason. Actor names reflect the current user profile.

The session must belong to an active user (401 otherwise). Shared project visibility requires active membership. Engineers see all project defects including closed ones. Contractors see only their current assignments. Hidden and missing defects return 404. Reassignment ends the previous assignment without adding a status event. Membership changes live in a separate table.

## Write contract for Asaad

Use the existing project and assignment guards, lock the defect and check the expected version. Use the authenticated actor. Call `record_transition` with the same database session and submission UUID as the business operation. It locks and checks workflow state, allocates the sequence and flushes. Commit evidence metadata, decision, event and request receipt together. Roll back on any failure. No application route updates or deletes history. Direct database administration remains outside this guarantee.

- SDA-16 creates a new numbered `repair_submissions` row for each attempt under its original assignment. Set `photos.submission_id` to that UUID. Inspection photos retain NULL. Transition to `Repair submitted`.
- SDA-17 reviews the pending row once. Lock it and reject repeated decisions. Require trimmed nonblank `rejection_reason` for `Rejected`. Set reviewer and timestamp in the same transaction. Verification uses `Verified`, a NULL reason and status `Closed`. Never edit an earlier attempt. Both review events reference the reviewed UUID.
- Reuse these columns and constraints. No duplicate migrations or repair endpoints are needed in this PR.

## PostgreSQL 17

Run `python -m alembic heads` and `python -m alembic upgrade head` from backend against the intended database. The graph joins `900aa94a02f8` and `a9f24a054cc8` at `6b0dd11b43c4`. Revision `eba50d31ac42` adds nullable text and a NOT VALID check so legacy rows survive while new writes enforce the decision rule. Revision `f13c28d93e92` replaces the inspection-only check with a composite defect and submission foreign key. Downgrade refuses to restore the old check when repair photos exist. Dropping the reason column loses reasons. Use disposable databases for rollback tests.
