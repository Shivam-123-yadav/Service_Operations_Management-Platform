from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
import os
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import Base, engine, get_db
from models import JobSheet, User
from schemas import (
    BranchCountResponse,
    EmployeeResponse,
    JobSheetInput,
    JobSheetPatch,
    JobSheetResponse,
    LoginRequest,
    RegisterRequest,
)
from security import (
    ACCESS_TOKEN_LIFETIME,
    BRANCH_NAMES,
    REFRESH_TOKEN_LIFETIME,
    check_job_access,
    decode_token,
    get_current_user,
    hash_password,
    make_token,
    require_read_access,
    require_write_access,
    revoke_refresh_token,
    verify_password,
    visible_jobs_query,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="KLICKIT Dashboard API",
    description="FastAPI backend for the KLICKIT job sheet dashboard.",
    version="1.0.0",
    lifespan=lifespan,
)

configured_origins = os.getenv(
    "CORS_ALLOWED_ORIGINS",
    "https://thirdpartyboseservice.com,https://www.thirdpartyboseservice.com",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in configured_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _job_query_params(
    query,
    user: User,
    branch: str | None,
    job_status: str | None,
    eta: str | None,
    eta_from: date | None,
    eta_to: date | None,
    search: str | None,
    ordering: str | None,
    api_view_style: bool,
):
    if api_view_style:
        if user.role not in {"admin", "viewer"} and user.branch:
            query = query.filter(JobSheet.branch == user.branch)
    else:
        query = visible_jobs_query(query, user)

    if branch and branch != "All":
        query = query.filter(JobSheet.branch == branch)
    if job_status and job_status != "All":
        query = query.filter(JobSheet.status == job_status)
    if eta and eta not in {"All", "Today", "Tomorrow"}:
        try:
            query = query.filter(JobSheet.eta == date.fromisoformat(eta))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="eta must be an ISO date.") from exc
    elif eta == "Today":
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        query = query.filter(JobSheet.eta == today)
    elif eta == "Tomorrow":
        tomorrow = datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)
        query = query.filter(JobSheet.eta == tomorrow)
    if eta_from:
        query = query.filter(JobSheet.eta >= eta_from)
    if eta_to:
        query = query.filter(JobSheet.eta <= eta_to)
    if search:
        match = f"%{search}%"
        if api_view_style:
            query = query.filter(JobSheet.job_no.ilike(match))
        else:
            query = query.filter(
                or_(
                    JobSheet.job_no.ilike(match),
                    JobSheet.branch.ilike(match),
                    JobSheet.status.ilike(match),
                )
            )

    order_fields = {
        "created_date": JobSheet.created_date,
        "eta": JobSheet.eta,
        "created_at": JobSheet.created_at,
    }
    if ordering:
        descending = ordering.startswith("-")
        key = ordering[1:] if descending else ordering
        if key not in order_fields:
            raise HTTPException(status_code=400, detail="Invalid ordering field.")
        order_column = order_fields[key]
        query = query.order_by(order_column.desc() if descending else order_column.asc())
    else:
        query = query.order_by(JobSheet.created_at.desc())
    return query


@app.get("/")
def root():
    return {"name": "KLICKIT Dashboard API", "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/auth/register/", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(status_code=400, detail={"username": ["A user with that username already exists."]})
    user = User(
        username=payload.username,
        email=payload.email,
        phone=payload.phone,
        branch=payload.branch,
        role="branch_user",
        password=hash_password(payload.password),
    )
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail="Registration could not be completed.") from exc
    return {
        "status": True,
        "message": "User registered successfully",
        "data": {
            "username": user.username,
            "email": user.email,
            "phone": user.phone,
            "branch": user.branch,
        },
    }


@app.post("/api/auth/login/")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == payload.username).first()
    if user is None or not user.is_active or not verify_password(payload.password, user.password):
        raise HTTPException(status_code=400, detail="Invalid username or password.")
    return {
        "status": True,
        "message": "Login Successful",
        "data": {
            "access": make_token(user, "access", ACCESS_TOKEN_LIFETIME),
            "refresh": make_token(user, "refresh", REFRESH_TOKEN_LIFETIME),
            "role": user.role,
            "branch": user.branch or "",
        },
    }


@app.post("/api/auth/logout/")
def logout(
    payload: dict,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    refresh = payload.get("refresh")
    if not isinstance(refresh, str) or not refresh:
        raise HTTPException(status_code=400, detail="Invalid Refresh Token")
    try:
        revoke_refresh_token(db, refresh)
    except (HTTPException, ValueError):
        raise HTTPException(status_code=400, detail="Invalid Refresh Token")
    return {"status": True, "message": "Logout Successfully"}


@app.get("/api/auth/employees/", response_model=list[EmployeeResponse])
def employees(
    branch: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    query = db.query(User).filter(User.is_active.is_(True))
    selected_branch = branch or user.branch
    if selected_branch:
        query = query.filter(User.branch == selected_branch)
    else:
        return []
    return [
        {"username": employee.username, "fullName": employee.full_name or employee.username}
        for employee in query.order_by(User.username).all()
    ]


def list_jobs(
    api_view_style: bool,
    filters: tuple,
    db: Session,
    user: User,
):
    require_read_access(user)
    query = _job_query_params(
        db.query(JobSheet),
        user,
        *filters,
        api_view_style=api_view_style,
    )
    return query.all()


def create_job(payload: JobSheetInput, db: Session, user: User):
    require_write_access(user)
    job = JobSheet(**payload.model_dump())
    db.add(job)
    try:
        db.commit()
        db.refresh(job)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail={"jobNo": ["This job number already exists."]}) from exc
    return job


def update_job(job_id: int, payload: JobSheetPatch, db: Session, user: User):
    job = db.get(JobSheet, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job sheet not found.")
    check_job_access(user, job, "PATCH")
    updates = payload.model_dump(exclude_unset=True)
    current = {
        "job_no": job.job_no,
        "branch": job.branch,
        "assigned_by": job.assigned_by,
        "status": job.status,
        "created_date": job.created_date,
        "eta": job.eta,
        "approved_eta": job.approved_eta,
        "advance_paid": job.advance_paid,
        "is_repaired": job.is_repaired,
    }
    current.update(updates)
    try:
        validated = JobSheetInput.model_validate(current).model_dump()
    except ValidationError as exc:
        errors = [
            {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
            for error in exc.errors()
        ]
        raise HTTPException(status_code=422, detail=errors) from exc
    for field, value in validated.items():
        setattr(job, field, value)
    try:
        db.commit()
        db.refresh(job)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail={"jobNo": ["This job number already exists."]}) from exc
    return job


def register_job_routes(prefix: str, api_view_style: bool):
    @app.get(f"{prefix}/jobsheets/", response_model=list[JobSheetResponse])
    def jobs_list(
        branch: str | None = Query(default=None),
        job_status: str | None = Query(default=None, alias="status"),
        eta: str | None = Query(default=None),
        eta_from: date | None = Query(default=None),
        eta_to: date | None = Query(default=None),
        search: str | None = Query(default=None),
        ordering: str | None = Query(default=None),
        db: Session = Depends(get_db),
        user: User = Depends(get_current_user),
    ):
        filters = (branch, job_status, eta, eta_from, eta_to, search, ordering)
        return list_jobs(api_view_style, filters, db, user)

    @app.post(f"{prefix}/jobsheets/", response_model=JobSheetResponse, status_code=201)
    def jobs_create(
        payload: JobSheetInput,
        db: Session = Depends(get_db),
        user: User = Depends(get_current_user),
    ):
        return create_job(payload, db, user)

    @app.get(f"{prefix}/jobsheets/stats/")
    def jobs_stats(
        db: Session = Depends(get_db),
        user: User = Depends(get_current_user),
    ):
        require_read_access(user)
        query = db.query(JobSheet)
        if user.role != "admin" and user.branch and user.branch != "Andheri":
            query = query.filter(JobSheet.branch == user.branch)
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        tomorrow = today + timedelta(days=1)

        def count(**criteria):
            return query.filter_by(**criteria).count()

        return {
            "total": query.count(),
            "pending": count(status="Pending"),
            "ready": count(status="Ready"),
            "approved_pending": count(status="Approved Pending"),
            "approved": count(status="Approved"),
            "closed": count(status="Closed"),
            "rejected": count(status="Rejected"),
            "repaired": query.filter(JobSheet.is_repaired.is_(True)).count(),
            "unrepaired": query.filter(JobSheet.is_repaired.is_(False)).count(),
            "today_eta": query.filter(JobSheet.eta == today).count(),
            "tomorrow_eta": query.filter(JobSheet.eta == tomorrow).count(),
        }

    @app.get(f"{prefix}/branches/", response_model=list[BranchCountResponse])
    def branch_counts(
        db: Session = Depends(get_db),
        user: User = Depends(get_current_user),
    ):
        require_read_access(user)
        query = db.query(JobSheet)
        if user.role != "admin" and user.branch and user.branch != "Andheri":
            query = query.filter(JobSheet.branch == user.branch)
        return [
            {"branch": branch, "count": query.filter(JobSheet.branch == branch).count()}
            for branch in BRANCH_NAMES
        ]

    @app.get(f"{prefix}/jobsheets/{{job_id}}/", response_model=JobSheetResponse)
    def jobs_detail_get(
        job_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(get_current_user),
    ):
        job = db.get(JobSheet, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job sheet not found.")
        check_job_access(user, job, "GET")
        return job

    @app.put(f"{prefix}/jobsheets/{{job_id}}/", response_model=JobSheetResponse)
    def jobs_detail_put(
        job_id: int,
        payload: JobSheetInput,
        db: Session = Depends(get_db),
        user: User = Depends(get_current_user),
    ):
        job = db.get(JobSheet, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job sheet not found.")
        check_job_access(user, job, "PUT")
        for field, value in payload.model_dump().items():
            setattr(job, field, value)
        try:
            db.commit()
            db.refresh(job)
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(status_code=400, detail={"jobNo": ["This job number already exists."]}) from exc
        return job

    @app.patch(f"{prefix}/jobsheets/{{job_id}}/", response_model=JobSheetResponse)
    def jobs_detail_patch(
        job_id: int,
        payload: JobSheetPatch,
        db: Session = Depends(get_db),
        user: User = Depends(get_current_user),
    ):
        return update_job(job_id, payload, db, user)

    @app.delete(f"{prefix}/jobsheets/{{job_id}}/", status_code=204)
    def jobs_detail_delete(
        job_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(get_current_user),
    ):
        job = db.get(JobSheet, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job sheet not found.")
        check_job_access(user, job, "DELETE")
        db.delete(job)
        db.commit()


register_job_routes("/api/generic", api_view_style=False)
register_job_routes("/api/apiview", api_view_style=True)
