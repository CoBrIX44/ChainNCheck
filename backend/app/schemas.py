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
