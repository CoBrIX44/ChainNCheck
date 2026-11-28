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
    value: float | str | None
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
    severity: str
    reference: str
    verify: bool
    enabled: bool
