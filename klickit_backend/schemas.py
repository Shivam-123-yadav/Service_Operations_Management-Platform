from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


BranchName = Literal["Andheri", "Thane", "Dadar", "Vashi"]
RoleName = Literal["admin", "branch_user", "viewer"]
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


class AdminUserInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=150)
    email: str = Field(default="", max_length=254)
    phone: str = Field(default="", max_length=15)
    branch: BranchName | None = None
    role: RoleName = "branch_user"
    first_name: str = Field(default="", max_length=150)
    last_name: str = Field(default="", max_length=150)
    is_active: bool = True
    is_staff: bool = False
    is_superuser: bool = False
    password: str = Field(min_length=8)

    @field_validator("username")
    @classmethod
    def clean_username(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field may not be blank.")
        return value


class AdminUserPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str | None = Field(default=None, min_length=1, max_length=150)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=15)
    branch: BranchName | None = None
    role: RoleName | None = None
    first_name: str | None = Field(default=None, max_length=150)
    last_name: str | None = Field(default=None, max_length=150)
    is_active: bool | None = None
    is_staff: bool | None = None
    is_superuser: bool | None = None
    password: str | None = Field(default=None, min_length=8)

    @field_validator(
        "email",
        "phone",
        "role",
        "first_name",
        "last_name",
        "is_active",
        "is_staff",
        "is_superuser",
        mode="before",
    )
    @classmethod
    def reject_null_values(cls, value):
        if value is None:
            raise ValueError("This field may not be null.")
        return value

    @field_validator("username")
    @classmethod
    def clean_username(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.strip()
            if not value:
                raise ValueError("This field may not be blank.")
        return value


class AdminUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    phone: str
    branch: str | None
    role: str
    first_name: str
    last_name: str
    is_active: bool
    is_staff: bool
    is_superuser: bool
    date_joined: datetime
    created_at: datetime
    updated_at: datetime


class JobSheetInput(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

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
    model_config = ConfigDict(populate_by_name=True)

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


class JobSheetPage(BaseModel):
    count: int
    next: str | None
    previous: str | None
    results: list[JobSheetResponse]


class EmployeeResponse(BaseModel):
    username: str
    fullName: str


class BranchCountResponse(BaseModel):
    branch: str
    count: int
