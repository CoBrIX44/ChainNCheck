import uuid
from datetime import datetime
from typing import Literal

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
