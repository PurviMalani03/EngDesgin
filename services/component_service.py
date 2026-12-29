# services/component_service.py
from typing import Iterable, Tuple
from sqlalchemy import select, or_
from sqlalchemy.orm import Session, joinedload

from db.models.component import (
    Component,
    ComponentRevision,
    Artifact,
    ArtifactType,
    ApprovalStatus,
    ValueSource,
    CADGeometryFeature,
)
from db.models.genealogy import ProjectComponent, UsageType
from storage.vault import store_file, get_full_path
from engines.cad.step_parser import parse_step_file, STEPParseError


def create_component_with_artifacts(
    db: Session,
    component_code: str,
    name: str,
    uploaded_files: Iterable[Tuple[str, bytes]],
    part_number: str | None = None,
    category: str | None = None,
    description: str | None = None,
    material_name: str | None = None,
    length_mm: float | None = None,
    width_mm: float | None = None,
    height_mm: float | None = None,
    weight_kg: float | None = None,
    revision_code: str = "01",
    project_id: int | None = None,
    quantity: int = 1,
) -> ComponentRevision:
    """
    Create a new Component, its initial ComponentRevision, store all uploaded
    files in the SHA-256 vault, extract STEP geometry automatically when present,
    and optionally link it to a Project.
    """
    code = component_code.strip().upper()
    existing = db.scalar(select(Component).where(Component.component_code == code))
    if existing:
        raise ValueError(f"Component code '{code}' already exists.")

    component = Component(
        component_code=code,
        name=name.strip(),
        part_number=part_number.strip() if part_number else None,
        category=category.strip() if category else None,
        description=description.strip() if description else None,
    )
    db.add(component)
    db.flush()

    revision = ComponentRevision(
        component_id=component.id,
        revision_code=revision_code.strip(),
        change_summary="Initial release",
        material_name=material_name.strip() if material_name else None,
        length_mm=length_mm,
        width_mm=width_mm,
        height_mm=height_mm,
        dimensions_source=ValueSource.USER_PROVIDED,
        weight_kg=weight_kg,
        weight_source=ValueSource.USER_PROVIDED,
        approval_status=ApprovalStatus.DRAFT,
    )
    db.add(revision)
    db.flush()

    extracted_geometry = False

    for idx, (filename, data) in enumerate(uploaded_files):
        artifact_type_str, rel_path, sha256_hash, size_bytes = store_file(filename, data)
        artifact_type = ArtifactType(artifact_type_str)
        artifact = Artifact(
            revision_id=revision.id,
            artifact_type=artifact_type,
            original_filename=filename,
            storage_rel_path=rel_path,
            sha256_hash=sha256_hash,
            file_size_bytes=size_bytes,
            is_primary=(idx == 0),
        )
        db.add(artifact)

        # Auto-extract geometry from the first valid STEP file uploaded
        if artifact_type == ArtifactType.CAD_STEP and not extracted_geometry:
            try:
                geom = parse_step_file(get_full_path(rel_path))
                geo_row = CADGeometryFeature(
                    revision_id=revision.id,
                    volume_mm3=geom.volume_mm3,
                    surface_area_mm2=geom.surface_area_mm2,
                    bbox_dx_mm=geom.bbox_dx_mm,
                    bbox_dy_mm=geom.bbox_dy_mm,
                    bbox_dz_mm=geom.bbox_dz_mm,
                    sorted_bbox_mm=geom.sorted_bbox_mm,
                    principal_moments=geom.principal_moments,
                    solid_count=geom.solid_count,
                    face_count=geom.face_count,
                    edge_count=geom.edge_count,
                    vertex_count=geom.vertex_count,
                    cylindrical_face_count=geom.cylindrical_face_count,
                    planar_face_count=geom.planar_face_count,
                    is_valid_solid=geom.is_valid_solid,
                    warnings=geom.warnings,
                )
                db.add(geo_row)

                # Fill bounding box dimensions automatically if user left them blank
                if revision.length_mm is None and revision.width_mm is None and revision.height_mm is None:
                    revision.length_mm = geom.bbox_dx_mm
                    revision.width_mm = geom.bbox_dy_mm
                    revision.height_mm = geom.bbox_dz_mm
                    revision.dimensions_source = ValueSource.CALCULATED

                extracted_geometry = True
            except STEPParseError:
                # Keep the file stored in the vault even if geometry extraction fails
                pass

    if project_id is not None:
        link = ProjectComponent(
            project_id=project_id,
            revision_id=revision.id,
            quantity=quantity,
            usage_type=UsageType.ORIGINAL,
            status_at_assignment=revision.approval_status.value,
        )
        db.add(link)

    db.commit()
    db.refresh(revision)
    return revision


def list_components(
    db: Session,
    search_query: str = "",
    material_filter: str = "",
) -> list[Component]:
    """List components with eager-loaded revisions, artifacts, and CAD geometry."""
    stmt = (
        select(Component)
        .options(
            joinedload(Component.revisions).joinedload(ComponentRevision.artifacts),
            joinedload(Component.revisions).joinedload(ComponentRevision.project_links),
            joinedload(Component.revisions).joinedload(ComponentRevision.geometry_features),
        )
        .order_by(Component.created_at.desc())
    )

    if search_query.strip():
        q = f"%{search_query.strip()}%"
        stmt = stmt.where(
            or_(
                Component.component_code.ilike(q),
                Component.name.ilike(q),
                Component.part_number.ilike(q),
                Component.description.ilike(q),
            )
        )

    components = list(db.scalars(stmt).unique().all())

    if material_filter.strip():
        mf = material_filter.strip().lower()
        components = [
            c for c in components
            if any((r.material_name or "").lower().find(mf) != -1 for r in c.revisions)
        ]

    return components
def link_revision_to_project(
    db: Session,
    project_id: int,
    revision_id: int,
    quantity: int = 1,
) -> ProjectComponent:
    """Link an existing immutable ComponentRevision to a Project as a reused part."""
    existing = db.scalar(
        select(ProjectComponent).where(
            ProjectComponent.project_id == project_id,
            ProjectComponent.revision_id == revision_id,
        )
    )
    if existing:
        existing.quantity += quantity
        db.commit()
        db.refresh(existing)
        return existing

    revision = db.get(ComponentRevision, revision_id)
    if revision is None:
        raise ValueError(f"Component revision id {revision_id} not found.")

    link = ProjectComponent(
        project_id=project_id,
        revision_id=revision_id,
        quantity=quantity,
        usage_type=UsageType.REUSED,
        status_at_assignment=revision.approval_status.value,
    )
    db.add(link)
    db.commit()
    db.refresh(link)
    return link
