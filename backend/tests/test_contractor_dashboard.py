"""SDA-15 acceptance criteria: contractors view the defects assigned to them."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from app.models.defect import Defect
from app.models.project_member import ProjectMember
from app.models.user import User


def add_member(db, project_id, email, role, password_hash):
    user = User(email=email, full_name=email.split("@")[0], password_hash=password_hash)
    db.add(user)
    db.flush()
    db.add(ProjectMember(project_id=project_id, user_id=user.id, role=role))
    db.commit()
    return user


def login(client, email, password):
    client.cookies.clear()
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.headers["X-CSRF-Token"]


@pytest.fixture
def site(client, inspection, register_draft, db_session, test_user):
    """An engineer session plus helpers to create assigned defects."""
    project, member, area, token = inspection
    password_hash = db_session.get(User, member.user_id).password_hash
    people = {
        name: add_member(
            db_session, project.id, f"{name}@example.com", "contractor", password_hash
        )
        for name in ("contractor1", "contractor2")
    }

    # Log in again only when the user changes: login is limited to 5 per minute.
    session = {"who": "engineer", "token": token}

    def as_engineer():
        if session["who"] != "engineer":
            session["token"] = login(client, test_user["email"], test_user["password"])
            session["who"] = "engineer"
        return session["token"]

    def approved_defect(description="Hairline crack", *, in_project=None, in_area=None):
        engineer_token = as_engineer()
        target_project = in_project or project
        target_area = in_area or area
        draft = register_draft(
            f"/projects/{target_project.id}/defects",
            {"area_id": str(target_area.id), "description": description},
            {"X-CSRF-Token": engineer_token, "X-Request-ID": str(uuid4())},
        )
        assert draft.status_code == 201, draft.text
        defect_id = UUID(draft.json()["id"])
        approval = client.post(
            f"/defects/{defect_id}/approval",
            headers={"X-CSRF-Token": engineer_token, "Idempotency-Key": str(uuid4())},
            json={"expected_version": 1, "description": description},
        )
        assert approval.status_code == 200, approval.text
        return defect_id

    def assign(defect_id, contractor, *, days=7, version=2):
        engineer_token = as_engineer()
        response = client.post(
            f"/defects/{defect_id}/assignment",
            headers={"X-CSRF-Token": engineer_token, "Idempotency-Key": str(uuid4())},
            json={
                "contractor_id": str(people[contractor].id),
                "due_date": (
                    datetime.now(UTC).date() + timedelta(days=days)
                ).isoformat(),
                "expected_version": version,
            },
        )
        assert response.status_code == 200, response.text
        return defect_id

    def view_as(contractor):
        if session["who"] != contractor:
            session["token"] = login(
                client, people[contractor].email, test_user["password"]
            )
            session["who"] = contractor

    return {
        "project": project,
        "token": token,
        "people": people,
        "approved_defect": approved_defect,
        "assign": assign,
        "view_as": view_as,
        "as_engineer": as_engineer,
        "csrf": lambda: session["token"],
    }


def test_contractor_sees_only_their_assigned_defects(client, site):
    mine = site["assign"](site["approved_defect"]("Crack above window"), "contractor1")
    site["assign"](site["approved_defect"]("Loose tile"), "contractor2")
    site["approved_defect"]("Not assigned yet")

    site["view_as"]("contractor1")
    response = client.get("/me/assigned-defects")

    assert response.status_code == 200
    items = response.json()
    assert [i["defect_id"] for i in items] == [str(mine)]
    item = items[0]
    assert item["description"] == "Crack above window"
    assert item["reference_code"]
    assert item["project"]["name"] == site["project"].name
    assert item["area"]["label"] == "East block"
    assert (item["status"], item["needs_action"], item["action_label"]) == (
        "Assigned",
        True,
        "Needs repair",
    )
    assert item["due_date"]


def test_contractor_opens_details_and_inspection_photos(client, site):
    defect_id = site["assign"](site["approved_defect"](), "contractor1")
    site["view_as"]("contractor1")

    detail = client.get(f"/me/assigned-defects/{defect_id}")
    assert detail.status_code == 200, detail.text
    assert [h["new_status"] for h in detail.json()["history"]] == [
        "Draft",
        "Approved",
        "Assigned",
    ]
    photos = client.get(f"/projects/{site['project'].id}/defects/{defect_id}/photos")
    assert photos.status_code == 200 and photos.json()


def test_statuses_that_need_action_come_first(client, site, db_session):
    ids = {}
    for status in ("Repair submitted", "Closed", "Rejected", "Assigned"):
        ids[status] = site["assign"](site["approved_defect"](status), "contractor1")
        if status != "Assigned":
            # Later workflow steps belong to other stories; set them directly.
            db_session.get(Defect, ids[status]).status = status
            db_session.commit()

    site["view_as"]("contractor1")
    items = client.get("/me/assigned-defects").json()
    flags = {i["status"]: (i["needs_action"], i["action_label"]) for i in items}

    assert flags == {
        "Assigned": (True, "Needs repair"),
        "Rejected": (True, "Needs resubmission"),
        "Repair submitted": (False, "Waiting for engineer review"),
        "Closed": (False, "Verified"),
    }
    assert {i["defect_id"] for i in items[:2]} == {
        str(ids["Assigned"]),
        str(ids["Rejected"]),
    }
    rejected = client.get("/me/assigned-defects", params={"status": "Rejected"}).json()
    assert [i["defect_id"] for i in rejected] == [str(ids["Rejected"])]
    assert (
        client.get("/me/assigned-defects", params={"status": "Banana"}).status_code
        == 422
    )


def test_empty_dashboard_is_ok(client, site):
    site["view_as"]("contractor1")
    response = client.get("/me/assigned-defects")
    assert response.status_code == 200
    assert response.json() == []


def test_other_contractors_defects_stay_hidden(client, site):
    defect_id = site["assign"](site["approved_defect"](), "contractor2")
    site["view_as"]("contractor1")
    assert client.get(f"/me/assigned-defects/{defect_id}").status_code == 404
    record = f"/projects/{site['project'].id}/defects/{defect_id}"
    assert client.get(record).status_code == 404
    assert client.get(record + "/photos").status_code == 404


def test_reassignment_moves_the_defect_between_dashboards(client, site):
    defect_id = site["assign"](site["approved_defect"](), "contractor1")
    site["assign"](defect_id, "contractor2", version=3)

    site["view_as"]("contractor1")
    assert client.get("/me/assigned-defects").json() == []
    assert client.get(f"/me/assigned-defects/{defect_id}").status_code == 404
    site["view_as"]("contractor2")
    assert [i["defect_id"] for i in client.get("/me/assigned-defects").json()] == [
        str(defect_id)
    ]


def test_deactivated_membership_hides_defects(client, site, db_session):
    site["assign"](site["approved_defect"](), "contractor1")
    membership = db_session.get(
        ProjectMember, (site["project"].id, site["people"]["contractor1"].id)
    )
    membership.active = False
    db_session.commit()

    site["view_as"]("contractor1")
    assert client.get("/me/assigned-defects").json() == []


def test_dashboard_requires_sign_in(client):
    client.cookies.clear()
    assert client.get("/me/assigned-defects").status_code == 401


def test_filter_by_project_and_status_across_two_projects(
    client, site, db_session, test_user
):
    from app.models.project import Project
    from app.models.site_area import SiteArea

    engineer = db_session.query(User).filter_by(email=test_user["email"]).one()
    contractor = site["people"]["contractor1"]
    project_a = site["project"]

    project_b = Project(name="Second project", created_by=engineer.id)
    db_session.add(project_b)
    db_session.flush()
    db_session.add_all(
        [
            ProjectMember(
                project_id=project_b.id, user_id=engineer.id, role="engineer"
            ),
            ProjectMember(
                project_id=project_b.id, user_id=contractor.id, role="contractor"
            ),
        ]
    )
    area_b = SiteArea(project_id=project_b.id, building="West block")
    db_session.add(area_b)
    db_session.commit()

    def make(status, project=None, area=None):
        defect_id = site["assign"](
            site["approved_defect"](status, in_project=project, in_area=area),
            "contractor1",
        )
        if status != "Assigned":
            db_session.get(Defect, defect_id).status = status
            db_session.commit()
        return defect_id

    a_assigned = make("Assigned")
    a_rejected = make("Rejected")
    b_assigned = make("Assigned", project_b, area_b)
    b_rejected = make("Rejected", project_b, area_b)

    site["view_as"]("contractor1")

    def ids(project, status):
        response = client.get(
            "/me/assigned-defects",
            params={"project_id": str(project.id), "status": status},
        )
        assert response.status_code == 200, response.text
        return [i["defect_id"] for i in response.json()]

    assert ids(project_a, "Rejected") == [str(a_rejected)]
    assert ids(project_a, "Assigned") == [str(a_assigned)]
    assert ids(project_b, "Rejected") == [str(b_rejected)]
    assert ids(project_b, "Assigned") == [str(b_assigned)]
    membership = db_session.get(ProjectMember, (project_b.id, contractor.id))
    membership.role = "engineer"
    db_session.commit()
    assert ids(project_b, "Rejected") == []
    assert ids(project_a, "Assigned") == [str(a_assigned)]


@pytest.mark.parametrize("change", ["removed", "engineer", "inactive_account"])
def test_dashboard_rechecks_access(client, site, db_session, change):
    defect = site["assign"](site["approved_defect"](), "contractor1")
    site["view_as"]("contractor1")
    path = "/me/assigned-defects"
    assert len(client.get(path).json()) == 1
    user = site["people"]["contractor1"]
    member = db_session.get(ProjectMember, (site["project"].id, user.id))
    if change == "removed":
        member.removed_at = datetime.now(UTC)
    elif change == "engineer":
        member.role = "engineer"
    else:
        user.is_active = False
    db_session.commit()
    if change == "inactive_account":
        assert (
            client.get(path).status_code
            == client.get(f"{path}/{defect}").status_code
            == 401
        )
    else:
        assert client.get(path).json() == []
        assert client.get(f"{path}/{defect}").status_code == 404
        assert client.get(f"/defects/{defect}/history").status_code == (
            200 if change == "engineer" else 404
        )


def test_dashboard_filters_and_archived_read_only(client, site, db_session):
    path = "/me/assigned-defects"
    ids = [
        site["assign"](site["approved_defect"](), "contractor1", days=n)
        for n in (7, 2, 2)
    ]
    site["view_as"]("contractor1")
    assert client.get(path + "?project_id=invalid").status_code == 422
    assert client.get(path + "?project_id=" + str(uuid4())).json() == []
    response = client.get(path)
    assert response.headers["cache-control"] == "no-store"
    assert [d["defect_id"] for d in response.json()] == [str(ids[i]) for i in (1, 2, 0)]
    site["project"].status = "archived"
    db_session.commit()
    items = client.get(path).json()
    assert len(items) == 3
    assert all(
        not d["needs_action"] and d["action_label"] == "Archived project" for d in items
    )


def test_dashboard_rejection_uses_shared_history(client, site, db_session, bucket):
    from sqlalchemy import select

    from app.models.defect_assignment import DefectAssignment
    from app.models.repair_submission import RepairSubmission
    from app.services.audit import record_transition
    from app.services.workflow import DefectStatus, ProjectRole

    defect_id = site["assign"](site["approved_defect"](), "contractor1")
    defect = db_session.get(Defect, defect_id)
    current = db_session.scalar(
        select(DefectAssignment).where(DefectAssignment.defect_id == defect_id)
    )
    attempt = RepairSubmission(
        defect_id=defect_id, assignment_id=current.id, attempt_no=1
    )
    db_session.add(attempt)
    db_session.flush()
    record_transition(
        db_session,
        defect,
        DefectStatus.REPAIR_SUBMITTED,
        current.contractor_id,
        ProjectRole.CONTRACTOR,
        attempt.id,
    )
    attempt.decision = "Rejected"
    attempt.reviewed_by = current.assigned_by
    attempt.reviewed_at = datetime.now(UTC)
    attempt.rejection_reason = "Reseal the edge"
    record_transition(
        db_session,
        defect,
        DefectStatus.REJECTED,
        current.assigned_by,
        ProjectRole.ENGINEER,
        attempt.id,
    )
    db_session.commit()
    site["view_as"]("contractor1")
    detail = client.get(f"/me/assigned-defects/{defect_id}")
    assert detail.headers["cache-control"] == "no-store"
    history = detail.json()["history"]
    shared = client.get(f"/defects/{defect_id}/history").json()
    assert history == [{k: v for k, v in h.items() if k != "actor_id"} for h in shared]
    assert [h["sequence_no"] for h in history] == [1, 2, 3, 4, 5]
    assert [h["rejection_reason"] for h in history] == [None] * 4 + ["Reseal the edge"]
    assert history[-1]["attempt_no"] == 1 and history[-1]["submission_id"] == str(
        attempt.id
    )
    reads = bucket.reads
    assert client.get(f"/defects/{defect_id}/report.pdf").status_code == 403
    assert bucket.reads == reads
    site["assign"](defect_id, "contractor2", version=5)
    site["view_as"]("contractor1")
    for route in (
        f"/me/assigned-defects/{defect_id}",
        f"/defects/{defect_id}/history",
        f"/projects/{site['project'].id}/defects/{defect_id}/photos",
    ):
        assert client.get(route).status_code == 404
