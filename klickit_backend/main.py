from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
import os
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import ValidationError
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.responses import JSONResponse

from database import Base, engine, get_db
from models import JobSheet, User
from schemas import (
    AdminUserInput,
    AdminUserPatch,
    AdminUserResponse,
    BranchCountResponse,
    EmployeeResponse,
    JobSheetInput,
    JobSheetPage,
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


def _validation_error_payload(errors):
    aliases = {
        "job_no": "jobNo",
        "created_date": "createdDate",
        "assigned_by": "assignedBy",
        "approved_eta": "approvedEta",
        "advance_paid": "advancePaid",
        "is_repaired": "isRepaired",
    }
    payload = {}
    for error in errors:
        location = error.get("loc", ())
        message = error.get("msg", "Invalid value.")
        if message.startswith("Value error, "):
            message = message.removeprefix("Value error, ")
        if not location and message.startswith("Closed jobs must be marked"):
            field = "isRepaired"
        else:
            field = location[-1] if location else "non_field_errors"
            field = aliases.get(field, field)
        payload.setdefault(field, []).append(message)
    return payload


@app.exception_handler(RequestValidationError)
async def handle_request_validation_error(_: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=_validation_error_payload(exc.errors()),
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
        if api_view_style:
            query = query.filter(JobSheet.job_no.ilike(f"%{search}%"))
        else:
            search_terms = search.replace(",", " ").split()
            for term in search_terms:
                match = f"%{term}%"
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


@app.get("/admin/", include_in_schema=False)
def admin_home():
    return HTMLResponse(
        """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>KLICKIT Admin</title><style>
body{font:15px system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#17212b}
header,.row{display:flex;align-items:center;justify-content:space-between;gap:1rem}
input,select,button{font:inherit;padding:.5rem;border:1px solid #aeb8c2;border-radius:4px}
button{cursor:pointer;background:#174ea6;color:#fff;border:0}button.danger{background:#a12622}
table{width:100%;border-collapse:collapse;margin:1rem 0 2rem}th,td{text-align:left;padding:.55rem;border-bottom:1px solid #ddd}
td input,td select{max-width:10rem}#message{min-height:1.5rem;color:#a12622}.token{width:min(35rem,70vw)}
</style></head><body>
<header><div><h1>KLICKIT Admin</h1><p>Manage user roles and branch assignments.</p></div><a href="/docs">API documentation</a></header>
<p>Paste an administrator access token, or use the signed-in dashboard token on this domain.</p>
<div class="row"><input id="token" class="token" type="password" placeholder="Admin access token"><button id="load">Load users</button></div>
<p id="message" role="status"></p>
<h2>Create user</h2><form id="create" class="row">
<input name="username" placeholder="Username" required><input name="email" type="email" placeholder="Email">
<input name="first_name" placeholder="First name"><input name="last_name" placeholder="Last name">
<input name="phone" placeholder="Phone"><select name="branch"><option value="">No branch</option>
<option>Andheri</option><option>Thane</option><option>Dadar</option><option>Vashi</option></select>
<select name="role"><option>branch_user</option><option>viewer</option><option>admin</option></select>
<label><input name="is_staff" type="checkbox" value="true"> Staff</label><label><input name="is_superuser" type="checkbox" value="true"> Superuser</label>
<input name="password" type="password" minlength="8" placeholder="Initial password" required><button>Create</button></form>
<h2>Users</h2><table><thead><tr><th>Username</th><th>Email</th><th>Phone</th><th>First name</th><th>Last name</th><th>Branch</th><th>Role</th><th>Active</th><th>Staff</th><th>Superuser</th><th>Actions</th></tr></thead><tbody id="users"></tbody></table>
<p>Job sheets can be managed from the dashboard or through the authenticated
<a href="/docs#/default/jobs_list_api_generic_jobsheets__get">jobsheet API</a>.</p>
<script>
const tokenInput=document.querySelector("#token"),message=document.querySelector("#message"),body=document.querySelector("#users");
tokenInput.value=localStorage.getItem("access_token")||localStorage.getItem("klickit_admin_token")||"";
const branches=["","Andheri","Thane","Dadar","Vashi"],roles=["admin","branch_user","viewer"];
function select(options,value){const el=document.createElement("select");for(const item of options){const o=document.createElement("option");o.value=item;o.textContent=item||"No branch";el.append(o)}el.value=value||"";return el}
function input(value,type="text"){const el=document.createElement("input");el.value=value||"";el.type=type;return el}
async function api(path,options={}){const token=tokenInput.value.trim();if(!token)throw Error("Admin access token required.");localStorage.setItem("klickit_admin_token",token);const res=await fetch(path,{...options,headers:{"Content-Type":"application/json",Authorization:`Bearer ${token}`,...options.headers}});if(!res.ok){const text=await res.text();throw Error(`${res.status}: ${text}`)}return res.status===204?null:res.json()}
function row(user){const tr=document.createElement("tr");const name=document.createElement("td");name.textContent=user.username;tr.append(name);
const email=input(user.email);const phone=input(user.phone);const first=input(user.first_name);const last=input(user.last_name);const branch=select(branches,user.branch);const role=select(roles,user.role);const active=document.createElement("input");active.type="checkbox";active.checked=user.is_active;const staff=document.createElement("input");staff.type="checkbox";staff.checked=user.is_staff;const superuser=document.createElement("input");superuser.type="checkbox";superuser.checked=user.is_superuser;
for(const node of [email,phone,first,last,branch,role,active,staff,superuser]){const td=document.createElement("td");td.append(node);tr.append(td)}
const actions=document.createElement("td"),save=document.createElement("button"),del=document.createElement("button");save.textContent="Save";del.textContent="Delete";del.className="danger";
const password=input("","password");password.placeholder="New password (optional)";
save.onclick=async()=>{try{const data={email:email.value,phone:phone.value,first_name:first.value,last_name:last.value,branch:branch.value||null,role:role.value,is_active:active.checked,is_staff:staff.checked,is_superuser:superuser.checked};if(password.value)data.password=password.value;await api(`/api/admin/users/${user.id}/`,{method:"PATCH",body:JSON.stringify(data)});message.textContent="User updated.";await load()}catch(e){message.textContent=e.message}};
del.onclick=async()=>{if(!confirm(`Delete ${user.username}?`))return;try{await api(`/api/admin/users/${user.id}/`,{method:"DELETE"});message.textContent="User deleted.";await load()}catch(e){message.textContent=e.message}};
actions.append(password,save,del);tr.append(actions);return tr}
async function load(){message.textContent="";try{const users=await api("/api/admin/users/");body.replaceChildren(...users.map(row))}catch(e){message.textContent=e.message}}
document.querySelector("#load").onclick=load;
document.querySelector("#create").onsubmit=async event=>{event.preventDefault();const data=Object.fromEntries(new FormData(event.currentTarget));data.branch=data.branch||null;try{await api("/api/admin/users/",{method:"POST",body:JSON.stringify(data)});event.currentTarget.reset();message.textContent="User created.";await load()}catch(e){message.textContent=e.message}};
if(tokenInput.value)load();
</script></body></html>"""
    )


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
    return query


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
        "advance_paid": _normalize_advance_paid(job.advance_paid),
        "is_repaired": job.is_repaired,
    }
    current.update(updates)
    try:
        validated = JobSheetInput.model_validate(current).model_dump()
    except ValidationError as exc:
        return JSONResponse(
            status_code=400, content=_validation_error_payload(exc.errors())
        )
    for field, value in validated.items():
        setattr(job, field, value)
    try:
        db.commit()
        db.refresh(job)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail={"jobNo": ["This job number already exists."]}) from exc
    return job


def _normalize_advance_paid(value):
    if value in ("1", 1, True):
        return "Paid"
    if value in ("0", 0, False):
        return "Unpaid"
    if value not in ("Paid", "Unpaid", "NA", None, ""):
        return "Unpaid"
    return value or "Unpaid"


def _job_response_page_url(request, page: int | None):
    if page is None:
        return None
    query = dict(request.query_params)
    query["page"] = str(page)
    return str(request.url.include_query_params(**query))


def _create_admin_user(payload: AdminUserInput, db: Session):
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(
            status_code=400,
            detail={"username": ["A user with that username already exists."]},
        )
    fields = payload.model_dump(exclude={"password"})
    user = User(password=hash_password(payload.password), **fields)
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail="User could not be created.") from exc
    return user


def _update_admin_user(user_id: int, payload: AdminUserPatch, db: Session):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    updates = payload.model_dump(exclude_unset=True)
    password = updates.pop("password", None)
    for field, value in updates.items():
        setattr(user, field, value)
    if password is not None:
        user.password = hash_password(password)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail={"username": ["A user with that username already exists."]},
        ) from exc
    return user


@app.get("/api/admin/users/", response_model=list[AdminUserResponse])
def admin_list_users(
    search: str | None = Query(default=None),
    role: str | None = Query(default=None),
    branch: str | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_user),
):
    require_write_access(admin)
    if admin.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access is required.")
    query = db.query(User)
    if search:
        match = f"%{search}%"
        query = query.filter(
            or_(
                User.username.ilike(match),
                User.email.ilike(match),
                User.first_name.ilike(match),
                User.last_name.ilike(match),
            )
        )
    if role:
        query = query.filter(User.role == role)
    if branch:
        query = query.filter(User.branch == branch)
    return query.order_by(User.username).all()


@app.post("/api/admin/users/", response_model=AdminUserResponse, status_code=201)
def admin_create_user(
    payload: AdminUserInput,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_user),
):
    if admin.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access is required.")
    return _create_admin_user(payload, db)


@app.get("/api/admin/users/{user_id}/", response_model=AdminUserResponse)
def admin_get_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_user),
):
    if admin.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access is required.")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    return user


@app.patch("/api/admin/users/{user_id}/", response_model=AdminUserResponse)
def admin_patch_user(
    user_id: int,
    payload: AdminUserPatch,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_user),
):
    if admin.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access is required.")
    return _update_admin_user(user_id, payload, db)


@app.put("/api/admin/users/{user_id}/", response_model=AdminUserResponse)
def admin_put_user(
    user_id: int,
    payload: AdminUserInput,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_user),
):
    if admin.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access is required.")
    updates = payload.model_dump(exclude={"password"})
    updates["password"] = payload.password
    return _update_admin_user(user_id, AdminUserPatch.model_validate(updates), db)


@app.delete("/api/admin/users/{user_id}/", status_code=204)
def admin_delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_user),
):
    if admin.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access is required.")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    db.delete(user)
    db.commit()


def register_job_routes(prefix: str, api_view_style: bool):
    @app.get(
        f"{prefix}/jobsheets/",
        response_model=list[JobSheetResponse] if api_view_style else JobSheetPage,
    )
    def jobs_list(
        request: Request,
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
        query = list_jobs(api_view_style, filters, db, user)
        if api_view_style:
            return query.all()

        page = 1
        raw_page = request.query_params.get("page", "1")
        try:
            page = int(raw_page)
            if page < 1:
                raise ValueError
        except ValueError as exc:
            raise HTTPException(status_code=404, detail="Invalid page.") from exc
        page_size = 10000
        start = (page - 1) * page_size
        total = query.count()
        return {
            "count": total,
            "next": _job_response_page_url(
                request, page + 1 if start + page_size < total else None
            ),
            "previous": _job_response_page_url(
                request, page - 1 if page > 1 else None
            ),
            "results": query.offset(start).limit(page_size).all(),
        }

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
