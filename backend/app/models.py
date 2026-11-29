"""SQLAlchemy models — mirrors DATABASE.md.

Types are portable: JSONB/vector on Postgres, JSON on SQLite (used by tests and Docker-less dev).
Chainage columns are numeric km (e.g. 123.450).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")
EMBED_DIM = 1024
EmbeddingType = JSON().with_variant(Vector(EMBED_DIM), "postgresql")
KM = Numeric(10, 3)

ROLES = ("admin", "reviewer", "approver", "consultant")
SEVERITIES = ("critical", "major", "minor", "info")
FINDING_STATUSES = ("open", "accepted", "rejected", "edited", "stale")


def _fk(target: str, nullable: bool = False, ondelete: str = "CASCADE") -> Any:
    return mapped_column(Uuid, ForeignKey(target, ondelete=ondelete), nullable=nullable, index=True)


class IdMixin:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------------------------------------------------------------- identity & projects
class User(IdMixin, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(20), default="reviewer")


class Project(IdMixin, Base):
    __tablename__ = "projects"
    name: Mapped[str] = mapped_column(String(500))
    nh_number: Mapped[str | None] = mapped_column(String(50))
    states: Mapped[list[str]] = mapped_column(JSONType, default=list)
    stage: Mapped[str] = mapped_column(String(30), default="dpr")  # feasibility|dpr|revision
    contract_mode: Mapped[str | None] = mapped_column(String(20))  # EPC|HAM|BOT
    status: Mapped[str] = mapped_column(String(30), default="draft")
    progress: Mapped[dict | None] = mapped_column(JSONType)
    created_by: Mapped[uuid.UUID | None] = _fk("users.id", nullable=True, ondelete="SET NULL")

    members: Mapped[list["ProjectMember"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class ProjectMember(Base):
    __tablename__ = "project_members"
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(20))
    project: Mapped[Project] = relationship(back_populates="members")


# ---------------------------------------------------------------- documents
class Document(IdMixin, Base):
    __tablename__ = "documents"
    project_id: Mapped[uuid.UUID] = _fk("projects.id")
    filename: Mapped[str] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    mime: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(10))  # pdf|xlsx
    volume_label: Mapped[str | None] = mapped_column(String(200))
    page_count: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="uploaded")
    error: Mapped[str | None] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    storage_path: Mapped[str | None] = mapped_column(String(1000))


class Page(IdMixin, Base):
    __tablename__ = "pages"
    __table_args__ = (UniqueConstraint("document_id", "page_no"),)
    document_id: Mapped[uuid.UUID] = _fk("documents.id")
    page_no: Mapped[int] = mapped_column(Integer)
    section: Mapped[str | None] = mapped_column(String(50))
    section_confidence: Mapped[float | None] = mapped_column(Float)
    text: Mapped[str | None] = mapped_column(Text)
    words: Mapped[list[dict] | None] = mapped_column(JSONType)  # [{t,x0,y0,x1,y1}]
    is_ocr: Mapped[bool] = mapped_column(Boolean, default=False)
    ocr_confidence: Mapped[float | None] = mapped_column(Float)
    image_path: Mapped[str | None] = mapped_column(String(1000))
    width: Mapped[float | None] = mapped_column(Float)
    height: Mapped[float | None] = mapped_column(Float)
    tables: Mapped[list[dict] | None] = mapped_column(JSONType)


class Sheet(IdMixin, Base):
    __tablename__ = "sheets"
    document_id: Mapped[uuid.UUID] = _fk("documents.id")
    name: Mapped[str] = mapped_column(String(200))
    n_rows: Mapped[int | None] = mapped_column(Integer)
    n_cols: Mapped[int | None] = mapped_column(Integer)


class Chunk(IdMixin, Base):
    __tablename__ = "chunks"
    page_id: Mapped[uuid.UUID] = _fk("pages.id")
    section: Mapped[str | None] = mapped_column(String(50))
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float] | None] = mapped_column(EmbeddingType)
    token_count: Mapped[int | None] = mapped_column(Integer)


# ---------------------------------------------------------------- project model
class Fact(IdMixin, Base):
    __tablename__ = "facts"
    __table_args__ = (Index("ix_facts_project_key", "project_id", "key"),)
    project_id: Mapped[uuid.UUID] = _fk("projects.id")
    key: Mapped[str] = mapped_column(String(200))  # e.g. project.length_km
    seq: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )  # extraction order (stable model)
    entity_type: Mapped[str | None] = mapped_column(String(50))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    entity_key: Mapped[str | None] = mapped_column(String(100), index=True)  # e.g. "MNB-5"
    section: Mapped[str | None] = mapped_column(String(50))
    label: Mapped[str | None] = mapped_column(String(500))
    flags: Mapped[list[str]] = mapped_column(JSONType, default=list)
    value_num: Mapped[Decimal | None] = mapped_column(Numeric(20, 6))
    value_text: Mapped[str | None] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(String(30))
    chainage_from: Mapped[Decimal | None] = mapped_column(KM)
    chainage_to: Mapped[Decimal | None] = mapped_column(KM)
    page_id: Mapped[uuid.UUID | None] = _fk("pages.id", nullable=True, ondelete="SET NULL")
    sheet_id: Mapped[uuid.UUID | None] = _fk("sheets.id", nullable=True, ondelete="SET NULL")
    cell: Mapped[str | None] = mapped_column(String(20))
    bbox: Mapped[list[float] | None] = mapped_column(JSONType)
    source_text: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    extractor: Mapped[str] = mapped_column(String(100))
    extractor_version: Mapped[str] = mapped_column(String(30))
    is_canonical: Mapped[bool] = mapped_column(Boolean, default=False)
    edited_by: Mapped[uuid.UUID | None] = _fk("users.id", nullable=True, ondelete="SET NULL")
    edited_value: Mapped[dict | None] = mapped_column(JSONType)


class _ProjectChild(IdMixin):
    project_id: Mapped[uuid.UUID] = _fk("projects.id")
    fact_ids: Mapped[list[str]] = mapped_column(JSONType, default=list)


class Segment(_ProjectChild, Base):
    __tablename__ = "segments"
    from_km: Mapped[Decimal] = mapped_column(KM)
    to_km: Mapped[Decimal] = mapped_column(KM)
    terrain: Mapped[str | None] = mapped_column(String(20))
    lane_config: Mapped[str | None] = mapped_column(String(30))
    carriageway_w: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    shoulder_w: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    median_w: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    row_w: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    design_speed: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    is_bypass: Mapped[bool] = mapped_column(Boolean, default=False)


class Curve(_ProjectChild, Base):
    __tablename__ = "curves"
    chainage: Mapped[Decimal] = mapped_column(KM)
    radius_m: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    superelevation: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    design_speed: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))


class Grade(_ProjectChild, Base):
    __tablename__ = "grades"
    from_km: Mapped[Decimal] = mapped_column(KM)
    to_km: Mapped[Decimal] = mapped_column(KM)
    gradient_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 3))
    vc_length_m: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))


class Structure(_ProjectChild, Base):
    __tablename__ = "structures"
    type: Mapped[str] = mapped_column(String(30))
    chainage: Mapped[Decimal | None] = mapped_column(KM)
    span_arrangement: Mapped[str | None] = mapped_column(String(200))
    total_length_m: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    vertical_clearance_m: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    proposal: Mapped[str | None] = mapped_column(String(30))


class Junction(_ProjectChild, Base):
    __tablename__ = "junctions"
    chainage: Mapped[Decimal | None] = mapped_column(KM)
    type: Mapped[str | None] = mapped_column(String(30))
    crossing_road: Mapped[str | None] = mapped_column(String(200))


class TrafficSurvey(_ProjectChild, Base):
    __tablename__ = "traffic_surveys"
    location_km: Mapped[Decimal | None] = mapped_column(KM)
    days: Mapped[int | None] = mapped_column(Integer)
    aadt: Mapped[Decimal | None] = mapped_column(Numeric(12, 1))
    pcu: Mapped[Decimal | None] = mapped_column(Numeric(12, 1))
    vehicle_mix: Mapped[dict | None] = mapped_column(JSONType)
    growth_rates: Mapped[dict | None] = mapped_column(JSONType)
    vdf: Mapped[dict | None] = mapped_column(JSONType)
    ldf: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    survey_date: Mapped[date | None] = mapped_column(Date)


class PavementDesign(_ProjectChild, Base):
    __tablename__ = "pavement_designs"
    carriageway: Mapped[str | None] = mapped_column(String(50))
    design_life_yr: Mapped[int | None] = mapped_column(Integer)
    design_msa: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    cbr: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    layers: Mapped[list[dict] | None] = mapped_column(JSONType)
    code_ref: Mapped[str | None] = mapped_column(String(50))


class BoqItem(_ProjectChild, Base):
    __tablename__ = "boq_items"
    bill: Mapped[str | None] = mapped_column(String(100))
    item_no: Mapped[str | None] = mapped_column(String(30))
    description: Mapped[str | None] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(String(20))
    qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 3))
    rate: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    sheet_id: Mapped[uuid.UUID | None] = _fk("sheets.id", nullable=True, ondelete="SET NULL")
    row: Mapped[int | None] = mapped_column(Integer)


class CostAbstract(_ProjectChild, Base):
    __tablename__ = "cost_abstract"
    head: Mapped[str] = mapped_column(String(200))
    amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 3))


class Clearance(_ProjectChild, Base):
    __tablename__ = "clearances"
    type: Mapped[str] = mapped_column(String(50))
    status: Mapped[str | None] = mapped_column(String(100))
    area_ha: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    chainage_from: Mapped[Decimal | None] = mapped_column(KM)
    chainage_to: Mapped[Decimal | None] = mapped_column(KM)


class LandAcquisition(_ProjectChild, Base):
    __tablename__ = "land_acquisition"
    village: Mapped[str | None] = mapped_column(String(200))
    stage: Mapped[str | None] = mapped_column(String(10))  # 3A|3D|3G
    area_ha: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    acquired_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))


# ---------------------------------------------------------------- rules & findings
class Rule(Base):
    __tablename__ = "rules"
    id: Mapped[str] = mapped_column(String(20), primary_key=True)  # 'GEOM-04'
    version: Mapped[str] = mapped_column(String(20), primary_key=True)  # content hash
    category: Mapped[str] = mapped_column(String(30))
    severity: Mapped[str] = mapped_column(String(10))
    definition: Mapped[dict] = mapped_column(JSONType)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    verify: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_by: Mapped[uuid.UUID | None] = _fk("users.id", nullable=True, ondelete="SET NULL")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CheckRun(IdMixin, Base):
    __tablename__ = "check_runs"
    project_id: Mapped[uuid.UUID] = _fk("projects.id")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rules_version_hash: Mapped[str | None] = mapped_column(String(64))
    model_versions: Mapped[dict | None] = mapped_column(JSONType)
    status: Mapped[str] = mapped_column(String(20), default="pending")


class Finding(IdMixin, Base):
    __tablename__ = "findings"
    __table_args__ = (UniqueConstraint("project_id", "dedupe_key"),)
    project_id: Mapped[uuid.UUID] = _fk("projects.id")
    check_run_id: Mapped[uuid.UUID | None] = _fk("check_runs.id", nullable=True, ondelete="SET NULL")
    rule_id: Mapped[str | None] = mapped_column(String(20), index=True)
    rule_version: Mapped[str | None] = mapped_column(String(20))
    reference: Mapped[str | None] = mapped_column(String(300))
    verify: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    severity: Mapped[str] = mapped_column(String(10))
    category: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(500))
    message: Mapped[str] = mapped_column(Text)
    suggested_comment: Mapped[str | None] = mapped_column(Text)
    chainage_from: Mapped[Decimal | None] = mapped_column(KM)
    chainage_to: Mapped[Decimal | None] = mapped_column(KM)
    computed: Mapped[dict | None] = mapped_column(JSONType)
    confidence: Mapped[float | None] = mapped_column(Float)
    origin: Mapped[str] = mapped_column(String(10), default="auto")  # auto|manual|llm
    status: Mapped[str] = mapped_column(String(10), default="open")
    final_comment: Mapped[str | None] = mapped_column(Text)
    dedupe_key: Mapped[str] = mapped_column(String(300))


class FindingEvidence(IdMixin, Base):
    __tablename__ = "finding_evidence"
    finding_id: Mapped[uuid.UUID] = _fk("findings.id")
    fact_id: Mapped[uuid.UUID | None] = _fk("facts.id", nullable=True, ondelete="SET NULL")
    page_id: Mapped[uuid.UUID | None] = _fk("pages.id", nullable=True, ondelete="SET NULL")
    sheet_id: Mapped[uuid.UUID | None] = _fk("sheets.id", nullable=True, ondelete="SET NULL")
    cell: Mapped[str | None] = mapped_column(String(20))
    bbox: Mapped[list[float] | None] = mapped_column(JSONType)
    quote: Mapped[str | None] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(20), default="reported")


class FindingEvent(IdMixin, Base):
    __tablename__ = "finding_events"
    finding_id: Mapped[uuid.UUID] = _fk("findings.id")
    user_id: Mapped[uuid.UUID | None] = _fk("users.id", nullable=True, ondelete="SET NULL")
    action: Mapped[str] = mapped_column(String(30))
    reason: Mapped[str | None] = mapped_column(Text)
    before: Mapped[dict | None] = mapped_column(JSONType)
    after: Mapped[dict | None] = mapped_column(JSONType)


# ---------------------------------------------------------------- knowledge base & audit
class CodeDoc(IdMixin, Base):
    __tablename__ = "code_docs"
    code: Mapped[str] = mapped_column(String(50))
    edition: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20))  # current|superseded


class CodeParam(IdMixin, Base):
    __tablename__ = "code_params"
    code_doc_id: Mapped[uuid.UUID] = _fk("code_docs.id")
    table_key: Mapped[str] = mapped_column(String(100))
    params: Mapped[dict] = mapped_column(JSONType)


class AuditLog(IdMixin, Base):
    __tablename__ = "audit_log"
    project_id: Mapped[uuid.UUID | None] = _fk("projects.id", nullable=True, ondelete="SET NULL")
    user_id: Mapped[uuid.UUID | None] = _fk("users.id", nullable=True, ondelete="SET NULL")
    action: Mapped[str] = mapped_column(String(50))
    target: Mapped[str | None] = mapped_column(String(200))
    payload: Mapped[dict | None] = mapped_column(JSONType)


class LlmCache(Base):
    __tablename__ = "llm_cache"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(30))
    response: Mapped[dict] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RuleOverride(Base):
    """Admin overrides of a YAML rule (enabled / severity / rule params). YAML stays the source default."""

    __tablename__ = "rule_overrides"
    rule_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    enabled: Mapped[bool | None] = mapped_column(Boolean)
    severity: Mapped[str | None] = mapped_column(String(10))
    params: Mapped[dict | None] = mapped_column(JSONType)
    updated_by: Mapped[uuid.UUID | None] = _fk("users.id", nullable=True, ondelete="SET NULL")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
