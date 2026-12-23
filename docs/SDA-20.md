# SDA-20 | Lifecycle verification

Karim Kanaan designed the reference scenario. Hadi Faraj split it into executable coverage and the pending repair workflow.

## Run locally

Use Python 3.12, the backend development requirements and an isolated PostgreSQL 17 instance. Configure the session secret and point both database URLs at the disposable database named `sitediary_test`. From backend run the following commands.

```sh
python -m alembic -x env=test upgrade head
python -m alembic -x env=test check
python -m pytest -q tests/test_e2e_lifecycle.py
python -m pytest -q
```

Backend CI runs the full suite on pull requests. No live AI key or R2 account is needed for these tests.

- **API coverage** uses FastAPI, PostgreSQL, fixture accounts and an in-memory storage bucket. It covers login, project creation, membership, site area, multipart inspection evidence, manual approval, assignment, contractor visibility, PDF authorization, reassignment, revocation and read-only history.
- **Fixture coverage** inserts downstream attempts and evidence using SQLAlchemy and the audit service. Real history and PDF routes verify seven ordered transitions, three images, two distinct attempts, one rejection with its reason and one verification. The screenshots and PDF use this type of data.
- **Pending** is the real repair portion of `test_manual_reference_lifecycle`. Once SDA-16 and SDA-17 land, submit the first repair with evidence as contractor, assert the contractor cannot verify it, reject as a second engineer, submit new evidence and verify as engineer. Run `verify_closed` against that result and remove the scenario skip. Do not count fixture coverage as full acceptance.

The expected order is Draft, Approved, Assigned, Repair submitted, Rejected, Repair submitted, Closed. See [SDA-18](SDA-18.md) for the write contract.

## Browser checks

Build and serve the frontend on localhost port 3000 with `NEXT_PUBLIC_API_URL=http://localhost:8000` set before building. With playwright-core and Edge available, run `node --test tests/browser/*.cjs` from the repository root in a shell that expands globs. Those suites intercept API requests. For live verification, use a separate local API and synthetic project. Open details as an engineer at desktop and mobile widths, compare the timeline with the downloaded PDF and render every page. Repeat as an assigned contractor and unrelated member, checking the API denials as well as button visibility.
