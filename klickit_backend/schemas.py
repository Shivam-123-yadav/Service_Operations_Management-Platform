from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


BranchName = Literal["Andheri", "Thane", "Dadar", "Vashi"]
JobStatusName = Literal[
    "Pending", "Ready", "Approved Pending", "Approved", "Closed", "Rejected"
]
AdvancePaidName = Literal["Paid", "Unpaid", "NA"]


class RegisterRequest(BaseModel):
    username: str = Field(min_length=1, max_length=150)
    email: str = Field(max_length=254)
    phone: str = Field(default="", max_length=15)
    branch: BranchName
    password: str = Field(min_length=8)

    @field_validator("username")
    @classmethod
    def username_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field may not be blank.")
        return value


class LoginRequest(BaseModel):
    username: str
    password: str


class JobSheetInput(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    job_no: str = Field(alias="jobNo", min_length=1, max_length=50)
    branch: BranchName
    assigned_by: str = Field(default="", alias="assignedBy", max_length=150)
    status: JobStatusName = "Pending"
    created_date: date = Field(alias="createdDate")
    eta: date
    approved_eta: date | None = Field(default=None, alias="approvedEta")
    advance_paid: AdvancePaidName = Field(default="Unpaid", alias="advancePaid")
    is_repaired: bool | None = Field(default=False, alias="isRepaired")

    @field_validator("job_no")
    @classmethod
    def clean_job_no(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Job sheet number can't be empty.")
        return value

    @field_validator("assigned_by")
    @classmethod
    def clean_assigned_by(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def closed_jobs_need_repair_status(self):
        if self.status == "Closed" and self.is_repaired is None:
            raise ValueError("Closed jobs must be marked as Repaired or Unrepaired.")
        return self


class JobSheetPatch(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    job_no: str | None = Field(default=None, alias="jobNo", min_length=1, max_length=50)
    branch: BranchName | None = None
    assigned_by: str | None = Field(default=None, alias="assignedBy", max_length=150)
    status: JobStatusName | None = None
    created_date: date | None = Field(default=None, alias="createdDate")
    eta: date | None = None
    approved_eta: date | None = Field(default=None, alias="approvedEta")
    advance_paid: AdvancePaidName | None = Field(default=None, alias="advancePaid")
    is_repaired: bool | None = Field(default=None, alias="isRepaired")

    @field_validator("job_no")
    @classmethod
    def clean_job_no(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.strip()
            if not value:
                raise ValueError("Job sheet number can't be empty.")
        return value

    @field_validator("assigned_by")
    @classmethod
    def clean_assigned_by(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None


class JobSheetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    job_no: str = Field(serialization_alias="jobNo")
    created_date: date = Field(serialization_alias="createdDate")
    branch: str
    assigned_by: str = Field(serialization_alias="assignedBy")
    status: str
    eta: date
    approved_eta: date | None = Field(serialization_alias="approvedEta")
    advance_paid: str | None = Field(serialization_alias="advancePaid")
    is_repaired: bool | None = Field(serialization_alias="isRepaired")
    created_at: datetime
    updated_at: datetime

    @field_validator("advance_paid", mode="before")
    @classmethod
    def normalize_advance_paid(cls, value):
        if value in ("1", 1, True):
            return "Paid"
        if value in ("0", 0, False):
            return "Unpaid"
        if value in ("Paid", "Unpaid", "NA", None, ""):
            return value or None
        return "Unpaid"


class EmployeeResponse(BaseModel):
    username: str
    fullName: str


class BranchCountResponse(BaseModel):
    branch: str
    count: int
