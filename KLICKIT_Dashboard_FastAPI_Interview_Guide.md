# KLICKIT Job Sheet Dashboard — Interview Guide (FastAPI Version)

> Is guide mein backend ko **FastAPI** ke hisaab se explain kiya gaya hai. Frontend (React + Vite) wahi hai jo aapke repo mein hai.
>
> **Zaroori note:** Aapke GitHub repo mein abhi backend **Django** mein hai. Agar interviewer GitHub kholega to Django code dikhega. Isliye do safe options hain:
> 1. Backend ko actually FastAPI mein port kar do (main isme madad kar sakta hoon), **ya**
> 2. Interview mein bolo: *"Original version Django mein tha, maine same backend ko FastAPI mein bhi rebuild kiya/design kiya hai."*
>
> Jo aap actually bana chuke ho wahi claim karo — code aur aapki baat match honi chahiye.

---

## 1. Ek line mein project (Elevator Pitch)

> "KLICKIT Job Sheet Dashboard ek full-stack web application hai jo ek **Bose service center** ki multiple branches (Andheri, Thane, Dadar, Vashi) ke **repair job sheets** track karta hai. Isme job create/edit/delete, status tracking (Pending → Approved → Closed/Rejected), ETA management, advance payment tracking, **role-based access** (Admin / Branch User / Viewer) aur ek **Analytics dashboard** hai. Frontend **React + Vite** mein hai, backend **FastAPI** mein, ORM **SQLAlchemy**, database **MySQL**, aur authentication **JWT** se hoti hai."

### 30-second version

1. **Problem:** 4 branches, har branch mein repair ke liye devices aate hain. Pehle sab Excel/manual tha — status, ETA, advance payment track karna mushkil tha.
2. **Solution:** Ek centralized dashboard jahan har job sheet ka record hai, branch-wise filter hota hai, aur har user ko sirf utna dikhta hai jitna uska role allow karta hai.
3. **Tech:** React 19 + Vite | FastAPI + Pydantic v2 | SQLAlchemy 2.0 + Alembic | JWT (PyJWT) + bcrypt | MySQL.
4. **Highlights:** Dependency-injection based RBAC, JWT login/logout with refresh-token revocation, Pydantic business validation (Closed job pe Repaired/Unrepaired compulsory), Alembic data migration se corrupted data fix, auto Swagger docs, custom SVG analytics charts.
5. **Deployment:** Uvicorn/Gunicorn workers, reverse proxy (Nginx) ke peeche, domain `thirdpartyboseservice.com` ke liye CORS configure.

---

## 2. Tech Stack — aur kyun choose kiya

| Layer | Technology | Kyun? (Interview answer) |
|---|---|---|
| Frontend | **React 19** | Component-based UI, reusable components (Sidebar, Modal, Drawer) |
| Build tool | **Vite** | Fast dev server + HMR, `/api` proxy se dev mein CORS issue nahi |
| Routing | **React Router DOM v7** | `/`, `/analytics`, `/login`, `/register` |
| Backend | **FastAPI** | Bahut fast (ASGI, Starlette pe based), type hints se automatic validation, **auto Swagger docs** (`/docs`), async support |
| Validation / Schemas | **Pydantic v2** | Request/response models, field + model validators, camelCase aliases |
| ORM | **SQLAlchemy 2.0** | Mature ORM, MySQL support, typed `Mapped[]` models |
| Migrations | **Alembic** | Schema + data migrations, version history |
| Auth | **PyJWT** (ya python-jose) + **passlib[bcrypt]** | Stateless JWT; passwords bcrypt se hash |
| CORS | FastAPI `CORSMiddleware` | Sirf allowed frontend domain se calls |
| DB driver | **PyMySQL** | MySQL connection |
| Server | **Uvicorn** (Gunicorn + Uvicorn workers in prod) | ASGI server |
| Config | **pydantic-settings** | `.env` se SECRET_KEY, DB URL load |

**"FastAPI hi kyun?"** — "Mujhe sirf REST API chahiye thi, frontend React mein alag hai. FastAPI lightweight hai, type hints se validation aur documentation dono free mil jaate hain, aur performance bahut achhi hai. Dependency Injection system se authentication aur role checks bahut clean tareeke se likhe ja sakte hain."

---

## 3. High-Level Architecture

```
┌──────────────────────────┐       HTTP (JSON)          ┌────────────────────────────┐        ┌─────────┐
│   React SPA (Vite)       │  ───── /api/... ────────▶  │   FastAPI (Uvicorn, ASGI)  │ ─────▶ │  MySQL  │
│                          │  Authorization: Bearer JWT │                            │ SQLAl- │         │
│ Login / Register         │                            │  routers/auth.py           │ chemy  └─────────┘
│ Dashboard (CRUD+filters) │  ◀──── JSON response ───── │  routers/jobsheets.py      │
│ Analytics (charts)       │                            │  deps.py (auth + RBAC)     │
│ localStorage: tokens,    │                            │  schemas/ (Pydantic)       │
│   role, branch, theme    │                            │  models/ (SQLAlchemy)      │
└──────────────────────────┘                            └────────────────────────────┘
```

- **Dev:** Vite `/api` requests ko proxy karta hai `http://localhost:3002` pe (`frontend/vite.config.js`). Backend: `uvicorn app.main:app --reload --port 3002`.
- **Production:** Nginx reverse proxy → Gunicorn with Uvicorn workers. `--proxy-headers` / `--forwarded-allow-ips` taaki app ko pata chale original request HTTPS thi.

---

## 4. Folder Structure — kya kahan hai

```
KLICKIT_Dashboard/
├── frontend/                        ← React app (same as repo)
│   ├── vite.config.js               ← /api proxy → localhost:3002
│   └── src/
│       ├── App.jsx                  ← Routes
│       ├── pages/  Login, Register, Dashboard, Analytics
│       ├── components/  Sidebar, JobFormModal, JobDrawer, Toast, PasswordField, RouteLine
│       └── utils/  api.js, auth.js, constants.js, dates.js, jobHelpers.js, useTheme.js
│
└── backend/                         ← FastAPI project
    ├── requirements.txt
    ├── alembic.ini
    ├── alembic/versions/            ← Migrations (schema + data-fix)
    ├── scripts/seed_jobsheets.py    ← Sample data script
    └── app/
        ├── main.py                  ← FastAPI() app, CORS middleware, routers include
        ├── config.py                ← Settings (SECRET_KEY, DB URL, token lifetimes) via .env
        ├── database.py              ← engine, SessionLocal, get_db() dependency
        ├── security.py              ← hash/verify password, create/decode JWT
        ├── deps.py                  ← get_current_user, require_roles, branch rules (RBAC ka dil)
        ├── enums.py                 ← Branch, Role, JobStatus, AdvancePaid (Python Enum)
        ├── models/
        │   ├── user.py              ← User table (role, branch, phone)
        │   ├── jobsheet.py          ← JobSheet table
        │   └── revoked_token.py     ← Logout ke baad blacklisted refresh tokens (jti)
        ├── schemas/
        │   ├── auth.py              ← LoginIn, TokenOut, RegisterIn, EmployeeOut
        │   └── jobsheet.py          ← JobSheetCreate, JobSheetUpdate, JobSheetOut, StatsOut
        ├── crud/jobsheet.py         ← DB query functions (list with filters, get, create, update, delete)
        └── routers/
            ├── auth.py              ← /api/auth/register, login, logout, employees
            └── jobsheets.py         ← /api/jobsheets CRUD, /stats, /branches
```

**Layered design (interview mein bolo):** "Router sirf HTTP handle karta hai, Pydantic schema validation karta hai, CRUD layer DB queries karti hai, aur `deps.py` authentication/authorization. Har layer ki ek zimmedari — Separation of Concerns."

---

## 5. Database Design (SQLAlchemy Models)

### 5.1 `User` (`models/user.py`)

| Column | Type | Matlab |
|---|---|---|
| `id` | Integer PK | |
| `username` | String, unique, indexed | Login id |
| `email` | String, unique | |
| `hashed_password` | String | **bcrypt hash** — plain password kabhi save nahi |
| `phone` | String(15) | |
| `role` | Enum: `admin`, `branch_user`, `viewer` (default `branch_user`) | Access level |
| `branch` | Enum: Andheri/Thane/Dadar/Vashi (nullable) | Employee ki branch |
| `is_active` | Boolean | Account disable karne ke liye |
| `created_at`, `updated_at` | DateTime (`server_default=func.now()`, `onupdate`) | Audit |

```python
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(150), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(SAEnum(Role), default=Role.BRANCH_USER)
    branch: Mapped[Branch | None] = mapped_column(SAEnum(Branch), nullable=True)
```

### 5.2 `JobSheet` (`models/jobsheet.py`)

| Column | Type | Matlab |
|---|---|---|
| `job_no` | String, **unique** | Job sheet number (e.g. `20320018110`) |
| `branch` | Enum Branch, indexed | Kis branch ka job |
| `assigned_by` | String | Kis employee ne assign kiya |
| `status` | Enum: Pending, Ready, Approved Pending, Approved, Closed, Rejected | Lifecycle |
| `created_date` | Date | Submission date |
| `eta` | Date | Expected completion |
| `approved_eta` | Date (nullable) | Approval ke baad final ETA |
| `advance_paid` | Enum: Paid / Unpaid / NA | Advance payment |
| `is_repaired` | Boolean (nullable) | Closed job repaired hua ya nahi |
| `created_at`, `updated_at` | DateTime | Audit |

- List query hamesha `order_by(JobSheet.created_at.desc())` → newest pehle.
- `class JobStatus(str, Enum)` → DB mein readable string, code mein `JobStatus.CLOSED` jaisa typo-safe constant, aur Pydantic automatically invalid value reject karta hai.

### 5.3 Job Status Lifecycle

```
 New ──▶ Pending ──▶ Approved Pending ──┬──▶ Approved ──▶ Ready ──▶ Closed (is_repaired True/False — COMPULSORY)
                     ("For Approval")   └──▶ Rejected
```

### 5.4 Migration ki kahani (Alembic) — achhi interview story

- Pehle `advance_paid` **Boolean** tha (paid / not paid).
- Business ko teesra option chahiye tha — **"NA" (Not Applicable)** — to column ko **String/Enum** mein badla.
- Type change ke baad purane rows mein `"1"` / `"0"` values reh gayi (corrupted data).
- **Solution:** Ek Alembic **data migration** likha:

```python
def upgrade():
    op.execute("UPDATE jobsheets SET advance_paid='Paid'   WHERE advance_paid IN ('1','true','True')")
    op.execute("UPDATE jobsheets SET advance_paid='Unpaid' WHERE advance_paid IN ('0','false','False')")
    op.execute("UPDATE jobsheets SET advance_paid='Unpaid' WHERE advance_paid NOT IN ('Paid','Unpaid','NA')")
```

- **Defense in depth:** Pydantic response schema mein `field_validator("advance_paid", mode="before")` se bhi normalisation, aur frontend ke `normalizeAdvancePaid()` (`utils/jobHelpers.js`) mein bhi.

> **Interview line:** "Field ka type Boolean se Choice mein badla to production data inconsistent ho gaya. Maine Alembic mein schema migration ke saath ek data migration likha jo purana data clean karta hai, aur response schema mein bhi normalisation rakha taaki galat value kabhi UI tak na pahunche."

Similarly `repaired` column ko naming consistency ke liye `is_repaired` rename kiya.

---

## 6. Backend — Request ka poora safar

### 6.1 App setup (`main.py`)

```python
app = FastAPI(title="KLICKIT API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,   # ["https://thirdpartyboseservice.com"]
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)
app.include_router(auth.router,      prefix="/api/auth", tags=["auth"])
app.include_router(jobsheets.router, prefix="/api",      tags=["jobsheets"])
```

Auto docs: **`/docs`** (Swagger UI) aur **`/redoc`** — bina kuch extra likhe.

### 6.2 DB Session dependency (`database.py`)

```python
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()     # har request ke baad connection wapas pool mein
```

### 6.3 Saare API Endpoints

**Auth (`routers/auth.py`)**

| Method | URL | Auth? | Kya karta hai |
|---|---|---|---|
| POST | `/api/auth/register` | No | Naya user (username, email, phone, branch, password ≥ 8), password bcrypt hash, role `branch_user` |
| POST | `/api/auth/login` | No | Password verify → `access`, `refresh`, `role`, `branch` return |
| POST | `/api/auth/refresh` | Refresh token | Naya access token |
| POST | `/api/auth/logout` | Yes | Refresh token ka `jti` **revoked_tokens** table mein save (blacklist) |
| GET | `/api/auth/employees?branch=Thane` | Yes | Branch ke employees ("Assigned by" dropdown) |

**Job Sheets (`routers/jobsheets.py`)**

| Method | URL | Kya karta hai |
|---|---|---|
| GET | `/api/jobsheets` | List + filters (`branch, status, eta, eta_from, eta_to, search, ordering, page, size`) |
| POST | `/api/jobsheets` | Create (viewer ko 403) |
| GET | `/api/jobsheets/{id}` | Single job |
| PATCH / PUT | `/api/jobsheets/{id}` | Update (branch check) |
| DELETE | `/api/jobsheets/{id}` | Sirf admin |
| GET | `/api/jobsheets/stats` | Status-wise counts |
| GET | `/api/branches` | Branch list |

Frontend mein bas `API_BASE` (`utils/constants.js`) ko FastAPI ke prefix pe point karna hai.

> **Note:** `/jobsheets/stats` route ko `/jobsheets/{id}` se **pehle** declare karna padta hai, warna FastAPI "stats" ko `id` samajh ke 422 dega. Achha detail hai interview ke liye.

### 6.4 Ek request ka flow (example: Job update)

`PATCH /api/jobsheets/12` body `{ "status": "Closed", "isRepaired": true }`

1. **CORSMiddleware** origin check karta hai.
2. FastAPI route ke **dependencies resolve** karta hai:
   - `get_db()` → DB session
   - `get_current_user()` → `Authorization: Bearer` header se token decode (`OAuth2PasswordBearer`), expiry/signature check, user DB se load. Invalid → **401**.
   - `require_write_access` → viewer hai to **403**.
3. Request body **Pydantic `JobSheetUpdate`** mein parse hoti hai → camelCase alias → snake_case, types check, `model_validator` business rule: *Closed hai to `is_repaired` True/False compulsory*. Fail → **422** with exact field error.
4. `crud.get_job(db, 12)` → nahi mila to **404**.
5. `ensure_branch_access(user, job)` → branch user dusri branch ka job → **403**.
6. `job_in.model_dump(exclude_unset=True)` → sirf bheje gaye fields update (partial update) → `db.commit()`.
7. Response `response_model=JobSheetOut` → camelCase JSON.

### 6.5 Pydantic Schemas (`schemas/jobsheet.py`) — important points

```python
class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)

class JobSheetBase(CamelModel):
    job_no: str
    branch: Branch
    status: JobStatus = JobStatus.PENDING
    created_date: date
    eta: date
    approved_eta: date | None = None
    advance_paid: AdvancePaid = AdvancePaid.UNPAID
    is_repaired: bool | None = None
    assigned_by: str | None = None

    @field_validator("job_no")
    @classmethod
    def strip_job_no(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("Job number cannot be empty")
        return v

    @model_validator(mode="after")
    def closed_needs_repair_state(self):
        if self.status == JobStatus.CLOSED and self.is_repaired is None:
            raise ValueError("Closed job must be marked Repaired or Unrepaired")
        return self
```

- **camelCase API:** `alias_generator=to_camel` → Python `job_no`, JSON `jobNo`. Frontend JS convention, backend Python convention.
- **Alag schemas:** `Create` (input), `Update` (sab fields optional — PATCH ke liye), `Out` (response, `from_attributes=True` se SQLAlchemy object directly convert).
- **Enums** se branch/status validation automatic.
- `response_model` ensure karta hai ki `hashed_password` jaise fields kabhi response mein leak na hon.

### 6.6 Filtering (`crud/jobsheet.py`)

```python
@router.get("/jobsheets", response_model=Page[JobSheetOut])
def list_jobs(
    branch: Branch | None = None,
    status: JobStatus | None = None,
    eta: date | None = None,
    eta_from: date | None = None,
    eta_to: date | None = None,
    search: str | None = None,
    ordering: Literal["created_date", "-created_date", "eta", "-eta", "-created_at"] = "-created_at",
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
): ...
```

- Query params **type hints se automatic validate** (galat date → 422).
- `search` → `job_no ILIKE %q%` OR branch/status.
- `ordering` ko `Literal` se allowlist kiya → koi arbitrary column pe sort nahi kar sakta (SQL injection / data leak se bachav).
- SQLAlchemy parameterized queries → SQL injection safe.

Example: `/api/jobsheets?branch=Thane&status=Pending&eta_from=2026-12-01&ordering=eta`

---

## 7. Authentication & Authorization (sabse important topic)

### 7.1 Authentication — JWT flow (`security.py`)

```
User ──(username, password)──▶ POST /api/auth/login
                                 │ user = db.query(User).filter_by(username=...)
                                 │ verify_password(plain, user.hashed_password)   ← bcrypt
                                 │ access  = jwt.encode({sub, role, type:"access",  exp: +24h}, SECRET_KEY, HS256)
                                 │ refresh = jwt.encode({sub, jti, type:"refresh", exp: +7d}, ...)
◀── { access, refresh, role, branch } ──┘

Frontend: localStorage mein access_token, refresh_token, role, branch
Har API call: utils/api.js → "Authorization: Bearer <access_token>"
Logout: POST /api/auth/logout {refresh} → jti → revoked_tokens table → localStorage clear
Refresh: revoked jti wala token reject
```

- **Access token:** 24 hours (improvement: 15 min), **Refresh token:** 7 days.
- `type` claim check karte hain taaki refresh token ko access token ki jagah use na kiya ja sake.
- Wrong username aur wrong password dono pe same message "Invalid credentials" → username enumeration se bachav.

**JWT kyun?** — "Stateless hai, server ko session store nahi karna padta, React SPA ke liye simple hai, aur future mein mobile app bhi same API use kar sakta hai."

### 7.2 Authorization — RBAC with Dependency Injection (`deps.py`)

FastAPI mein permissions **dependencies** se likhe:

```python
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    payload = decode_token(token, expected_type="access")   # invalid/expired → 401
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(401, "Invalid user")
    return user

def require_write_access(user: User = Depends(get_current_user)) -> User:
    if user.role == Role.VIEWER:
        raise HTTPException(403, "Viewers have read-only access")
    return user

def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != Role.ADMIN:
        raise HTTPException(403, "Admin only")
    return user

def can_access_all_branches(user: User) -> bool:
    return user.role in (Role.ADMIN, Role.VIEWER) or user.branch == Branch.ANDHERI

def ensure_branch_access(user: User, job: JobSheet):
    if not can_access_all_branches(user) and job.branch != user.branch:
        raise HTTPException(403, "Not allowed for this branch")
```

| Role | Dekh sakta hai | Create / Edit | Delete | Analytics |
|---|---|---|---|---|
| **Admin** | Saari branches | Haan | Haan | Haan |
| **Viewer** | Saari branches (read-only) | Nahi | Nahi | Nahi |
| **Branch User** | Sirf apni branch | Apni branch ke jobs | **Nahi** | Nahi |
| **Branch User — Andheri** | Saari branches (head office) | Sab branches | Nahi | Nahi |

Rules **teen jagah** enforce:
1. **Route dependencies** (`require_write_access`, `require_admin`) → request/operation level.
2. **`ensure_branch_access()`** → specific record level (update/get).
3. **List query filter** → `if not can_access_all_branches(user): query = query.filter(JobSheet.branch == user.branch)`.
4. **Frontend** → sirf UX ke liye buttons hide (`getVisibleBranches()`, JobDrawer mein Delete sirf admin, Analytics redirect).

> **Interview line:** "Frontend pe button hide karna sirf UX hai, security nahi. Asli check FastAPI dependencies mein hai — koi Postman se direct DELETE bheje to bhi branch user ko 403 milega."

---

## 8. Frontend — Pages aur Components (same as repo)

### 8.1 Routing (`App.jsx`)

| Route | Page | Access |
|---|---|---|
| `/login` | Login | Sab (logged-in → `/`) |
| `/register` | Register | Sab |
| `/` | Dashboard | Logged-in |
| `/analytics` | Analytics | Sirf admin |

### 8.2 API Layer (`utils/api.js`)

- `apiRequest(path, options)` — central wrapper: token header lagata hai, non-2xx pe error throw (FastAPI ka `{"detail": ...}` message), 204 pe `null`.
- `fetchJobs()`, `createJobAPI()`, `updateJobAPI()` (PATCH), `deleteJobAPI()`, `fetchEmployees(branch)`.
- **401 aaye to** logout karke `/login` bhejna (ya refresh endpoint call).

### 8.3 Dashboard (`pages/Dashboard.jsx`)

1. Mount pe auth check → jobs fetch.
2. **Filtering `useMemo`** mein (branch, status, Repaired/Unrepaired, submission date, ETA Today/Tomorrow, search).
3. **Stat cards:** Total, Pending, Ready, For Approval, Approved, Closed, Rejected (+ admin ko Repaired/Unrepaired).
4. Filter chips + date picker + Reset.
5. Table — branch-wise color, status stamp.
6. Pagination 20 rows/page.
7. Row click → **JobDrawer** (details, Edit/Delete).
8. Create/Update/Delete → reload + toast.
9. Escape key se modal/drawer close (listener cleanup).
10. Dark/Light theme (`useTheme`).

### 8.4 Job Form (`components/JobFormModal.jsx`)

- **Create:** status locked "Pending", approved ETA disabled.
- **Edit:** job no, branch, dates locked; status, advance paid, approved ETA editable.
- **Closed** → Repaired/Unrepaired compulsory (frontend + Pydantic validator dono).
- Branch change → employees fetch; 1 employee ho to auto-select; `cancelled` flag se race condition avoid.

### 8.5 Analytics (`pages/Analytics.jsx`) — Admin only

- KPIs: Total, Open, Closed, Rejected, Avg cycle time.
- Job volume line chart (7/14/30/90 days), status donut, branch bars, repair outcome.
- **Custom SVG charts** (koi library nahi).

---

## 9. End-to-end user journey (demo script)

1. **Register** → `POST /api/auth/register` → password bcrypt hash → role `branch_user`.
2. **Admin** role change karta hai (admin-only endpoint `PATCH /api/auth/users/{id}/role` ya DB/SQLAdmin panel).
3. **Login** → JWT + role/branch → Dashboard.
4. Thane user sirf Thane ke jobs dekhta hai; admin sab.
5. **New Job** → Pending → `POST` → toast.
6. **Update** → Approved Pending → Approved → Closed + Repaired → `PATCH`.
7. **Filter** "ETA Today".
8. **Analytics** — branch load, repair success.
9. **Logout** → refresh token revoke → localStorage clear.

Bonus demo: **`/docs` kholke** Swagger UI se live API test dikhao — interviewer ko bahut impress karta hai.

---

## 10. Challenges jo solve kiye (STAR format)

1. **Advance Paid data corruption** — Boolean → Choice → Alembic data migration + Pydantic normalisation + frontend normalisation.
2. **Role-based visibility** — 3 roles + Andheri special case → reusable FastAPI dependencies + list query branch filter.
3. **Closed job ka repair status** — Pydantic `model_validator` + frontend conditional field.
4. **Python vs JS naming** — Pydantic `alias_generator=to_camel`.
5. **CORS** — dev mein Vite proxy, prod mein `CORSMiddleware` with exact domain.
6. **Route ordering bug** — `/jobsheets/stats` ko `{id}` route se pehle rakhna.
7. **Partial update** — `model_dump(exclude_unset=True)` taaki PATCH mein na bheje fields `None` se overwrite na hon.
8. **Race condition** in employee dropdown — `useEffect` cleanup.
9. **Legacy HTML/JS → React** refactor.

---

## 11. Improvements / Future Scope

**Security**
- Secrets `.env` mein (`pydantic-settings`), production mein `/docs` disable ya protect.
- Register open hai → admin approval / invite-based.
- `/employees` endpoint pe bhi branch permission.
- JWT localStorage (XSS risk) → refresh token **httpOnly cookie**, access token 15 min + auto refresh.
- Login pe **rate limiting** (`slowapi`).

**Performance**
- Server-side pagination + filtering use karna (frontend abhi sab ek saath laata hai).
- Stats ek hi query: `select(func.count().filter(JobSheet.status == "Pending"), ...)` ya `GROUP BY status`.
- `branch`, `status`, `eta` pe indexes.
- **Async** SQLAlchemy (`asyncmy`/`aiomysql`) high concurrency ke liye.
- Frontend mein SWR / React Query.

**Code quality**
- Branch constants ek jagah (`enums.py`) ya `branches` table with ForeignKey.
- Status transitions ka state machine (Closed → Pending na ho).
- **Tests:** `pytest` + FastAPI `TestClient`, `app.dependency_overrides` se fake user inject karke permission tests.
- Audit log (kisne kab status badla).
- Docker, CI/CD, TypeScript.

---

## 12. Interview Questions + Answers (FastAPI focused)

**Q1. FastAPI aur Django/Flask mein kya fark hai?**
A: Django full-stack "batteries included" hai (ORM, admin, templates). Flask minimal hai. FastAPI API-focused hai, ASGI/async support, type hints se automatic validation aur OpenAPI docs. Mere project mein frontend alag React app tha, isliye mujhe sirf fast, well-documented API chahiye thi.

**Q2. Dependency Injection (`Depends`) kya hai, aapne kahan use kiya?**
A: Function ke parameter mein `Depends(x)` dene se FastAPI pehle `x` chalata hai aur result inject karta hai. Maine `get_db` (DB session), `get_current_user` (JWT verify), `require_write_access`, `require_admin` (RBAC) ke liye use kiya. Fayda: reusable, testable (`dependency_overrides`), aur route code clean.

**Q3. Pydantic kya karta hai?**
A: Request body/query ka parsing + type validation, custom validators (`field_validator`, `model_validator`), response serialization (`response_model` — extra fields filter), aur OpenAPI schema generation.

**Q4. 401 vs 403 vs 422?**
A: 401 — authenticated nahi (token missing/invalid/expired). 403 — authenticated hai par permission nahi (viewer delete kare). 422 — request validation fail (Pydantic error, jaise Closed bina repair status).

**Q5. JWT kaise kaam karta hai?**
A: `header.payload.signature`. Payload mein user id (`sub`), `exp`, `type`. Server SECRET_KEY se signature verify karta hai — DB lookup ke bina. Access short-lived, refresh long-lived. JWT stateless hai isliye logout ke liye refresh token ka `jti` revoked table mein save kiya.

**Q6. Password kaise store kiya?**
A: Kabhi plain text nahi. `passlib` bcrypt se hash (salt automatically), login pe `verify_password`.

**Q7. Sync vs async endpoints?**
A: `async def` tab jab andar await-able I/O ho (async DB driver, httpx). Sync SQLAlchemy ke saath maine `def` endpoints rakhe — FastAPI unhe threadpool mein chalata hai, event loop block nahi hota. Async def ke andar blocking call karna galti hai.

**Q8. Alembic kyun? Schema vs data migration?**
A: SQLAlchemy khud migrations nahi karta; Alembic version-controlled migrations deta hai (`alembic revision --autogenerate`, `alembic upgrade head`). Schema migration columns badalta hai, data migration (`op.execute`) existing rows ka data — maine advance_paid fix kiya.

**Q9. Partial update (PATCH) kaise kiya?**
A: Update schema mein sab fields optional, aur `model_dump(exclude_unset=True)` — sirf jo fields client ne bheje wahi update.

**Q10. CORS kya hai?**
A: Browser cross-origin calls block karta hai jab tak server allow na kare. `CORSMiddleware` mein sirf apna domain allow kiya; dev mein Vite proxy.

**Q11. Frontend role check kaafi hai?**
A: Nahi, localStorage koi bhi badal sakta hai. Har rule backend dependencies mein enforce.

**Q12. 1 lakh job sheets ho jayein to?**
A: Server-side pagination (`page`, `size` params ready), DB-side filtering, indexes, aggregate stats query, caching (Redis), async DB driver.

**Q13. Testing kaise karoge?**
A: `pytest` + `TestClient`; test DB (SQLite/MySQL container); `app.dependency_overrides[get_current_user] = lambda: fake_branch_user` se har role ke liye permission tests — jaise branch user DELETE kare to 403.

**Q14. Deployment?**
A: Frontend `vite build` → static files Nginx se. Backend `gunicorn app.main:app -k uvicorn.workers.UvicornWorker -w 4 -b 127.0.0.1:3002` Nginx reverse proxy ke peeche, HTTPS Nginx pe, `--forwarded-allow-ips` se proxy headers trust. Migrations deploy ke time `alembic upgrade head`.
*(Jo setup aapne actually kiya, wahi bolna.)*

**Q15. Admin panel kaise?**
A: FastAPI mein built-in admin nahi hai. Admin-only endpoints (`require_admin`) banaye; chahein to **SQLAdmin** library se ready admin UI add ho sakta hai.

**Q16. Seed data?**
A: `python scripts/seed_jobsheets.py` — pehle `job_no` check karke insert, taaki dobara chalane pe duplicate na bane (idempotent).

---

## 13. Quick Revision Cheat-Sheet (5 minute pehle padho)

- **Kya:** Multi-branch Bose service center ka job sheet tracker.
- **Stack:** React 19 + Vite | FastAPI + Pydantic v2 | SQLAlchemy 2.0 + Alembic | JWT + bcrypt | MySQL | Uvicorn.
- **2 routers:** `auth` (register, login, refresh, logout, employees) + `jobsheets` (CRUD, stats, branches).
- **Tables:** `users(role, branch, phone, hashed_password)`, `jobsheets(job_no, branch, status, eta, approved_eta, advance_paid, is_repaired, assigned_by)`, `revoked_tokens(jti)`.
- **3 roles:** Admin (sab), Viewer (read-only), Branch User (apni branch, no delete) + Andheri = all branches.
- **RBAC:** `Depends(get_current_user)` → `require_write_access` / `require_admin` → `ensure_branch_access` → list query branch filter.
- **Business rules:** Closed → Repaired/Unrepaired compulsory (`model_validator`). Create → Pending fixed. Edit → job no/branch/dates locked.
- **Data story:** advance_paid Boolean → Paid/Unpaid/NA, Alembic data migration.
- **Status codes:** 401 auth, 403 permission, 404 not found, 422 validation.
- **Frontend:** 4 pages, central `apiRequest`, useMemo filters, 20/page, SVG charts, dark/light theme.
- **Improvements:** httpOnly cookies, rate limiting, server-side pagination, pytest tests, async DB, Docker/CI.
