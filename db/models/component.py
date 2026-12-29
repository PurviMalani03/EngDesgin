# db/models/component.py
from datetime import datetime, timezone
import enum
from sqlalchemy import (
    String, Text, Float, Integer, Boolean, DateTime,
    ForeignKey, Enum, UniqueConstraint, JSON
)

from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.base import Base


class ApprovalStatus(str, enum.Enum):
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    OBSOLETE = "obsolete"


class ValueSource(str, enum.Enum):
    CALCULATED = "calculated"
    ESTIMATED = "estimated"
    ASSUMED = "assumed"
    USER_PROVIDED = "user_provided"


class ArtifactType(str, enum.Enum):
    CAD_STEP = "cad_step"
    CAD_STL = "cad_stl"
    CAD_FREECAD = "cad_freecad"
    SKETCH_DXF = "sketch_dxf"
    DRAWING_PDF = "drawing_pdf"
    SKETCH_IMAGE = "sketch_image"
    BOM_EXCEL = "bom_excel"
    SPEC_DOC = "spec_doc"
    OTHER = "other"


class Component(Base):
    """Master logical identity of a component (e.g., BR-001)."""
    __tablename__ = "components"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    component_code: Mapped[str] = mapped_column(String(48), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    part_number: Mapped[str | None] = mapped_column(String(100), index=True, nullable=True)
    category: Mapped[str | None] = mapped_column(String(100), index=True, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    parent_component_id: Mapped[int | None] = mapped_column(
        ForeignKey("components.id", ondelete="SET NULL"), nullable=True
    )
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    revisions: Mapped[list["ComponentRevision"]] = relationship(
        back_populates="component", cascade="all, delete-orphan", order_by="ComponentRevision.created_at"
    )
    children: Mapped[list["Component"]] = relationship(back_populates="parent", remote_side=[id])
    parent: Mapped["Component | None"] = relationship(remote_side=[id], overlaps="children")


class ComponentRevision(Base):
    """Immutable revision snapshot of a component (e.g., BR-001 Rev 01)."""
    __tablename__ = "component_revisions"
    __table_args__ = (
        UniqueConstraint("component_id", "revision_code", name="uq_component_revision"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    component_id: Mapped[int] = mapped_column(ForeignKey("components.id", ondelete="CASCADE"), nullable=False)
    revision_code: Mapped[str] = mapped_column(String(16), nullable=False)
    change_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    material_name: Mapped[str | None] = mapped_column(String(120), index=True, nullable=True)
    length_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    width_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    height_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    dimensions_source: Mapped[ValueSource] = mapped_column(
        Enum(ValueSource), default=ValueSource.USER_PROVIDED, nullable=False
    )
    weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    weight_source: Mapped[ValueSource] = mapped_column(
        Enum(ValueSource), default=ValueSource.USER_PROVIDED, nullable=False
    )

    approval_status: Mapped[ApprovalStatus] = mapped_column(
        Enum(ApprovalStatus), default=ApprovalStatus.DRAFT, index=True, nullable=False
    )
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    component: Mapped["Component"] = relationship(back_populates="revisions")
    artifacts: Mapped[list["Artifact"]] = relationship(
        back_populates="revision", cascade="all, delete-orphan"
    )
    project_links: Mapped[list["ProjectComponent"]] = relationship(back_populates="revision")
    geometry_features: Mapped["CADGeometryFeature | None"] = relationship(
        back_populates="revision", uselist=False, cascade="all, delete-orphan"
    )



class Artifact(Base):
    """Registry of immutable files stored in the SHA-256 vault."""
    __tablename__ = "artifacts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    revision_id: Mapped[int] = mapped_column(ForeignKey("component_revisions.id", ondelete="CASCADE"), nullable=False)
    artifact_type: Mapped[ArtifactType] = mapped_column(Enum(ArtifactType), index=True, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_rel_path: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    revision: Mapped["ComponentRevision"] = relationship(back_populates="artifacts")

class CADGeometryFeature(Base):
    """Extracted 3D B-Rep geometry descriptors linked 1:1 to a ComponentRevision."""
    __tablename__ = "cad_geometry_features"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    revision_id: Mapped[int] = mapped_column(
        ForeignKey("component_revisions.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    volume_mm3: Mapped[float] = mapped_column(Float, nullable=False)
    surface_area_mm2: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_dx_mm: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_dy_mm: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_dz_mm: Mapped[float] = mapped_column(Float, nullable=False)
    sorted_bbox_mm: Mapped[list] = mapped_column(JSON, nullable=False)
    principal_moments: Mapped[list] = mapped_column(JSON, nullable=False)
    solid_count: Mapped[int] = mapped_column(Integer, nullable=False)
    face_count: Mapped[int] = mapped_column(Integer, nullable=False)
    edge_count: Mapped[int] = mapped_column(Integer, nullable=False)
    vertex_count: Mapped[int] = mapped_column(Integer, nullable=False)
    cylindrical_face_count: Mapped[int] = mapped_column(Integer, nullable=False)
    planar_face_count: Mapped[int] = mapped_column(Integer, nullable=False)
    is_valid_solid: Mapped[bool] = mapped_column(Boolean, nullable=False)
    warnings: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    extracted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    revision: Mapped["ComponentRevision"] = relationship(back_populates="geometry_features")
