"""Create synthetic demo accounts and locations for project management."""

import os
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import text

from app.core.access import hasher
from app.core.db import get_engine


def demo_id(name: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"urn:sitediary:project-area-demo:{name}")


def run() -> None:
    password = os.environ.get("DEMO_PASSWORD", "")
    if len(password) < 12:
        raise SystemExit("Set DEMO_PASSWORD to at least 12 characters for the synthetic accounts.")
    password_hash = hasher.hash(password)
    accounts = {
        "engineer1": "Engineer One",
        "engineer2": "Engineer Two",
        "contractor1": "Contractor One",
        "engineer_b": "Engineer B",
    }
    with get_engine().begin() as conn:
        for name, full_name in accounts.items():
            conn.execute(
                text("""
                INSERT INTO users(id,email,full_name,password_hash,can_create_projects) VALUES (:id,:email,:name,:password,:eligible)
                ON CONFLICT (id) DO NOTHING
            """),
                {
                    "id": demo_id(name),
                    "email": f"{name}@example.test",
                    "name": full_name,
                    "password": password_hash,
                    "eligible": name == "engineer1",
                },
            )
        for letter, owner in [("A", "engineer1"), ("B", "engineer_b")]:
            project = demo_id("project" + letter)
            conn.execute(
                text("""
                INSERT INTO projects(id,name,created_by) VALUES (:id,:name,:owner) ON CONFLICT (id) DO NOTHING
            """),
                {"id": project, "name": "Test Project " + letter, "owner": demo_id(owner)},
            )
            members = ["engineer1", "engineer2", "contractor1"] if letter == "A" else ["engineer_b"]
            for member in members:
                conn.execute(
                    text("""
                    INSERT INTO project_members(project_id,user_id,role) VALUES (:project,:user,:role)
                    ON CONFLICT (project_id,user_id) DO NOTHING
                """),
                    {
                        "project": project,
                        "user": demo_id(member),
                        "role": "contractor" if member == "contractor1" else "engineer",
                    },
                )
            for number, room in enumerate(["Apt 3B / Bedroom", "Stairwell"]):
                conn.execute(
                    text("""
                    INSERT INTO site_areas(id,project_id,building,floor,room) VALUES (:id,:project,:block,'Floor 3',:room)
                    ON CONFLICT (id) DO NOTHING
                """),
                    {
                        "id": demo_id(f"area{letter}{number}"),
                        "project": project,
                        "block": "Block " + letter,
                        "room": room,
                    },
                )
    print("Synthetic projects, site areas and four accounts are ready.")


if __name__ == "__main__":
    run()
