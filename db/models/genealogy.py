# db/models/genealogy.py
from datetime import datetime, timezone
import enum
from sqlalchemy import String, Text, Integer, DateTime, ForeignKey, Enum, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.base import Base


class UsageType(str, enum.Enum):
    ORIGINAL = "original"
    REUSED = "reused"
    MODIFIED = "modified"


class ProjectComponent(Base):
    """Tracks which exact component revision is used in each project."""
    __tablename__ = "project_components"
    __table_args__ = (
        UniqueConstraint("project_id", "revision_id", name="uq_project_revision"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    revision_id: Mapped[int] = mapped_column(ForeignKey("component_revisions.id", ondelete="RESTRICT"), nullable=False)
    parent_link_id: Mapped[int | None] = mapped_column(
        ForeignKey("project_components.id", ondelete="SET NULL"),
        nullable=True,
    )

    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    usage_type: Mapped[UsageType] = mapped_column(Enum(UsageType), default=UsageType.ORIGINAL, nullable=False)
    status_at_assignment: Mapped[str | None] = mapped_column(String(32), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    added_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    project: Mapped["Project"] = relationship(back_populates="component_links")
    revision: Mapped["ComponentRevision"] = relationship(back_populates="project_links")

class ProjectRequirement(Base):
    __tablename__ = "project_requirements"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False, index=True)
    component_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    part_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    quantity: Mapped[int] = mapped_column(default=1, nullable=False)
