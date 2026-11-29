"""Membership-scoped projects and structured project locations."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header
from sqlalchemy import Connection, text

from app.core.access import Actor, membership
from app.core.db import get_engine
from app.core.errors import Problem
from app.schemas.projects import Area, AreaCreate, Project, ProjectCreate, ProjectDetail, Result
from app.services.receipts import finish, reserve

router = APIRouter(tags=["Projects and site areas"])
RequestKey = Annotated[
    UUID,
    Header(
        alias="Idempotency-Key", description="Generate a UUID for each new action. Reuse it on retries."
    ),
]
AREA_COLUMNS = """id, project_id, building, floor, room, grid_line, active,
                  concat_ws(' / ', building, floor, room, grid_line) AS label"""


def active_areas(conn: Connection, project_id: UUID) -> list[Area]:
    rows = conn.execute(
        text(f"""
        SELECT {AREA_COLUMNS} FROM site_areas WHERE project_id=:id AND active ORDER BY label, id
    """),
        {"id": project_id},
    ).mappings()
    return [Area.model_validate(row) for row in rows]


@router.get("/projects", response_model=Result[list[Project]])
def list_projects(actor: Actor) -> dict:
    with get_engine().connect() as conn:
        rows = (
            conn.execute(
                text("""
            SELECT p.id,p.name,p.status,p.created_by,p.created_at,m.role
            FROM projects p JOIN project_members m ON m.project_id=p.id
            JOIN users u ON u.id=m.user_id
            WHERE m.user_id=:actor AND m.active AND m.removed_at IS NULL AND u.is_active
            ORDER BY p.name,p.id
        """),
                {"actor": actor.id},
            )
            .mappings()
            .all()
        )
        return {"data": rows}


@router.post("/projects", status_code=201, response_model=Result[Project])
def create_project(body: ProjectCreate, actor: Actor, key: RequestKey) -> dict:
    with get_engine().begin() as conn:
        eligible = conn.scalar(
            text("""
            SELECT can_create_projects FROM users WHERE id=:actor AND is_active FOR SHARE
        """),
            {"actor": actor.id},
        )
        if not eligible:
            raise Problem(403, "FORBIDDEN", "Your account does not have permission to create projects.")
        prior = reserve(conn, actor.id, key, "create_project", None, body.model_dump())
        if prior:
            membership(conn, UUID(prior["data"]["id"]), actor.id, lock=True)
            return prior
        project_id = conn.scalar(
            text("""
            INSERT INTO projects(name,created_by) VALUES (:name,:actor) RETURNING id
        """),
            {"name": body.name, "actor": actor.id},
        )
        conn.execute(
            text("""
            INSERT INTO project_members(project_id,user_id,role) VALUES (:id,:actor,'engineer')
        """),
            {"id": project_id, "actor": actor.id},
        )
        return finish(conn, actor.id, key, membership(conn, project_id, actor.id))


@router.get("/projects/{project_id}", response_model=Result[ProjectDetail])
def open_project(project_id: UUID, actor: Actor) -> dict:
    with get_engine().begin() as conn:
        project = membership(conn, project_id, actor.id, lock=True)
        return {"data": ProjectDetail(**project.model_dump(), areas=active_areas(conn, project_id))}


@router.get("/projects/{project_id}/areas", response_model=Result[list[Area]])
def list_areas(project_id: UUID, actor: Actor) -> dict:
    with get_engine().begin() as conn:
        membership(conn, project_id, actor.id, lock=True)
        return {"data": active_areas(conn, project_id)}


@router.post("/projects/{project_id}/areas", status_code=201, response_model=Result[Area])
def create_area(project_id: UUID, body: AreaCreate, actor: Actor, key: RequestKey) -> dict:
    with get_engine().begin() as conn:
        project = membership(conn, project_id, actor.id, lock=True)
        if project.role != "engineer":
            raise Problem(403, "FORBIDDEN", "Only project engineers can add site areas.")
        if project.status == "archived":
            raise Problem(409, "INVALID_STATE", "Archived projects are read-only.")
        fields = body.model_dump()
        prior = reserve(conn, actor.id, key, "create_area", project_id, fields)
        if prior:
            return prior
        row = (
            conn.execute(
                text(f"""
            INSERT INTO site_areas(project_id,building,floor,room,grid_line)
            VALUES (:project,:building,:floor,:room,:grid_line) RETURNING {AREA_COLUMNS}
        """),
                {**fields, "project": project_id},
            )
            .mappings()
            .one()
        )
        return finish(conn, actor.id, key, Area.model_validate(row))
