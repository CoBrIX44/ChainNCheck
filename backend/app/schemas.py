import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Role = Literal["admin", "reviewer", "approver", "consultant"]
Stage = Literal["feasibility", "dpr", "revision"]


class RegisterIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=8, max_length=200)
    role: Role = "reviewer"


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    name: str
    role: Role


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=500)
    nh_number: str | None = None
    states: list[str] = []
    stage: Stage = "dpr"
    contract_mode: Literal["EPC", "HAM", "BOT"] | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    nh_number: str | None
    states: list[str]
    stage: str
    contract_mode: str | None
    status: str
    created_at: datetime


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    filename: str
    kind: str
    sha256: str
    page_count: int | None
    status: str
    error: str | None
    created_at: datetime


class ProjectStatus(BaseModel):
    status: str
    progress: dict[str, Any] | None


class PageOut(BaseModel):
    document_id: uuid.UUID
    page_no: int
    section: str | None
    section_confidence: float | None
    is_ocr: bool
    ocr_confidence: float | None
    width: float | None
    height: float | None
    text: str | None
    words: list[list[Any]] | None
    tables: list[dict[str, Any]] | None
    image_url: str


class FactOut(BaseModel):
    id: uuid.UUID
    key: str
    entity: str | None
    value: float | str | bool | None
    edited_value: Any | None
    unit: str | None
    chainage_from: float | None
    chainage_to: float | None
    document_id: uuid.UUID | None
    filename: str | None
    page_no: int | None
    sheet: str | None
    cell: str | None
    bbox: list[float] | None
    quote: str | None
    section: str | None
    label: str | None
    confidence: float
    extractor: str
    flags: list[str]
    is_canonical: bool


class FactEdit(BaseModel):
    value: float | str
    reason: str | None = Field(default=None, max_length=1000)


FindingStatus = Literal["open", "accepted", "rejected", "edited", "stale"]
SeverityT = Literal["critical", "major", "minor", "info"]


class EvidenceOut(BaseModel):
    document_id: uuid.UUID | None
    filename: str | None
    page_no: int | None
    sheet: str | None
    cell: str | None
    bbox: list[float] | None
    quote: str | None
    role: str
    fact_id: uuid.UUID | None


class FindingOut(BaseModel):
    id: uuid.UUID
    rule_id: str | None
    category: str
    severity: SeverityT
    status: FindingStatus
    title: str
    message: str
    suggested_comment: str | None
    final_comment: str | None
    chainage_from: float | None
    chainage_to: float | None
    computed: dict[str, Any] | None
    confidence: float | None
    origin: str
    reference: str | None
    verify: bool
    evidence: list[EvidenceOut]


class FindingUpdate(BaseModel):
    status: Literal["open", "accepted", "rejected"] | None = None
    final_comment: str | None = Field(default=None, max_length=5000)
    reason: str | None = Field(default=None, max_length=1000)


class ManualFindingIn(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    message: str = Field(min_length=1, max_length=5000)
    severity: Literal["critical", "major", "minor", "info"] = "major"
    category: str = Field(default="manual", max_length=30)
    document_id: uuid.UUID | None = None
    page_no: int | None = None
    bbox: list[float] | None = Field(default=None, min_length=4, max_length=4)
    quote: str | None = Field(default=None, max_length=2000)
    chainage_from: float | None = None
    chainage_to: float | None = None


class FindingSummary(BaseModel):
    total: int
    by_severity: dict[str, int]
    by_category: dict[str, int]
    by_status: dict[str, int]
    open_blocking: int  # open critical + major


class RuleOut(BaseModel):
    id: str
    title: str
    category: str
    severity: str  # effective
    default_severity: str
    reference: str
    verify: bool
    enabled: bool  # effective
    default_enabled: bool
    check: str
    message: str
    comment: str
    params: dict[str, Any]  # effective
    default_params: dict[str, Any]
    overridden: bool
    version: str


class RuleOverrideIn(BaseModel):
    enabled: bool | None = None
    severity: Literal["critical", "major", "minor", "info"] | None = None
    params: dict[str, Any] | None = None


class DryRunIn(RuleOverrideIn):
    project_id: uuid.UUID


# ---------------------------------------------------------------- overview
class StripSegment(BaseModel):
    id: str
    from_km: float
    to_km: float
    terrain: str | None
    design_speed: float | None
    bypass: bool


class StripStructure(BaseModel):
    id: str
    type: str
    label: str | None
    chainage: float
    span: str | None
    vertical_clearance_m: float | None


class StripCurve(BaseModel):
    id: str
    chainage: float
    radius_m: float | None
    design_speed: float | None


class StripGrade(BaseModel):
    id: str
    from_km: float
    to_km: float
    gradient_pct: float | None


class StripClearance(BaseModel):
    id: str
    type: str | None
    status: str | None
    from_km: float | None
    to_km: float | None


class Strip(BaseModel):
    start_km: float | None
    end_km: float | None
    segments: list[StripSegment]
    structures: list[StripStructure]
    curves: list[StripCurve]
    grades: list[StripGrade]
    clearances: list[StripClearance]


class CompletenessItem(BaseModel):
    group: str
    key: str
    label: str
    present: bool
    where: str | None
    missing: list[str] = []


class Completeness(BaseModel):
    items: list[CompletenessItem]
    present: int
    total: int
    score: float | None


class CostBenchmark(BaseModel):
    civil_cr: float
    length_km: float
    per_km_cr: float
    config: str
    terrain: str
    band: list[float] | None
    within: bool
    source: str
    where: str | None


class Pin(BaseModel):
    id: uuid.UUID
    rule_id: str | None
    severity: SeverityT
    status: FindingStatus
    title: str
    message: str
    chainage_from: float
    chainage_to: float


class ReviewState(BaseModel):
    total: int
    decided: int
    open_critical: int
    open_major: int
    accepted_critical: int
    readiness: Literal["ready", "not_ready"]


class OverviewProject(BaseModel):
    name: str | None
    nh_number: str | None
    lane_config: str | None
    length_km: float | None
    tpc_cr: float | None
    eirr_pct: float | None


class OverviewOut(BaseModel):
    project: OverviewProject
    strip: Strip
    completeness: Completeness
    cost: CostBenchmark | None
    pins: list[Pin]
    review: ReviewState


# ---------------------------------------------------------------- ask
class AskPassage(BaseModel):
    doc: str
    page: int
    section: str | None
    snippet: str
    score: float
    document_id: uuid.UUID | None


class AskCitation(BaseModel):
    doc: str
    page: int
    quote: str
    document_id: uuid.UUID | None


class AskFact(BaseModel):
    key: str
    entity: str | None
    value: float | str | bool | None
    unit: str | None
    where: str
    document_id: uuid.UUID | None
    filename: str | None
    page_no: int | None
    sheet: str | None
    cell: str | None
    bbox: list[float] | None
    quote: str | None


class AskOut(BaseModel):
    question: str
    mode: Literal["extractive", "llm"]
    answer: str | None
    insufficient: bool = False
    citations: list[AskCitation]
    passages: list[AskPassage]
    facts: list[AskFact]
    llm: bool


# ---------------------------------------------------------------- rule dry run
class DryRunItem(BaseModel):
    severity: SeverityT
    message: str
    chainage_from: float | None


class DryRunOut(BaseModel):
    rule_id: str
    project_id: uuid.UUID
    current: list[DryRunItem]
    proposed: list[DryRunItem]
    added: list[DryRunItem]
    removed: list[DryRunItem]
    changed: list[DryRunItem]
