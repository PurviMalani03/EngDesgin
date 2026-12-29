# services/project_service.py
from sqlalchemy import select
from sqlalchemy.orm import Session
from db.models.user_project import Project, ProjectStatus


def create_project(
    db: Session,
    project_code: str,
    name: str,
    description: str | None = None,
    status: ProjectStatus = ProjectStatus.ACTIVE,
) -> Project:
    """Create a new engineering project."""
    code = project_code.strip().upper()
    existing = db.scalar(select(Project).where(Project.project_code == code))
    if existing:
        raise ValueError(f"Project with code '{code}' already exists.")

    project = Project(
        project_code=code,
        name=name.strip(),
        description=description.strip() if description else None,
        status=status,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def list_projects(db: Session) -> list[Project]:
    """Return all projects ordered by newest first."""
    return list(db.scalars(select(Project).order_by(Project.created_at.desc())).all())


def get_project_by_id(db: Session, project_id: int) -> Project | None:
    return db.get(Project, project_id)
from sqlalchemy import select, or_
from db.models.component import Component
from db.models.genealogy import ProjectRequirement


def add_requirement(
    db: Session,
    project_id: int,
    name: str,
    component_code: str | None = None,
    part_number: str | None = None,
    quantity: int = 1,
) -> ProjectRequirement:
    req = ProjectRequirement(
        project_id=project_id,
        name=name.strip(),
        component_code=component_code.strip().upper() if component_code and component_code.strip() else None,
        part_number=part_number.strip().upper() if part_number and part_number.strip() else None,
        quantity=quantity,
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    return req


def match_project_requirements(db: Session, project_id: int) -> list[dict]:
    reqs = db.scalars(
        select(ProjectRequirement).where(ProjectRequirement.project_id == project_id)
    ).all()

    results = []
    for r in reqs:
        filters = []
        if r.component_code:
            filters.append(Component.component_code == r.component_code)
        if r.part_number:
            filters.append(Component.part_number == r.part_number)
        if not filters and r.name:
            filters.append(Component.name.ilike(f"%{r.name}%"))

        matched_comp = db.scalar(select(Component).where(or_(*filters))) if filters else None
        results.append({
            "req": r,
            "matched_component": matched_comp,
        })
    return results

